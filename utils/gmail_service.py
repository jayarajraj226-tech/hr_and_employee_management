import base64
import hashlib
import hmac
import json
import os
import re
import secrets
from contextlib import closing
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.utils import parseaddr
from urllib.parse import urlencode

import requests

from database import get_connection
from models.leave import Leave

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"

GMAIL_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]


def get_oauth_config():
    """Load Google OAuth 2.0 client settings from Streamlit Secrets or env vars."""
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.environ.get("GOOGLE_REDIRECT_URI", "http://localhost:8501").strip()

    try:
        import streamlit as st

        oauth_secrets = st.secrets.get("google_oauth")
        if oauth_secrets:
            client_id = str(oauth_secrets.get("client_id", client_id)).strip()
            client_secret = str(oauth_secrets.get("client_secret", client_secret)).strip()
            redirect_uri = str(oauth_secrets.get("redirect_uri", redirect_uri)).strip()
    except Exception:
        pass

    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
    }


def is_oauth_configured():
    """Return True if Google OAuth client_id and client_secret are configured."""
    cfg = get_oauth_config()
    return bool(cfg["client_id"] and cfg["client_secret"])


def _signing_key():
    """Derive a key for signing OAuth state and protecting stored tokens."""
    cfg = get_oauth_config()
    seed = cfg["client_secret"] or "workforce-pro-local-fallback-key"
    return hashlib.sha256(seed.encode("utf-8")).digest()


def _encrypt_token(token_value):
    """Encrypt an OAuth token string before storing in SQLite."""
    if not token_value:
        return None
    raw = token_value.encode("utf-8")
    key = _signing_key()
    stream = hashlib.sha256(key + b"token-enc").digest()
    encrypted = bytes(b ^ stream[i % len(stream)] for i, b in enumerate(raw))
    return "enc:" + base64.urlsafe_b64encode(encrypted).decode("ascii")


def _decrypt_token(stored_value):
    """Decrypt an OAuth token string retrieved from SQLite."""
    if not stored_value:
        return None
    if not stored_value.startswith("enc:"):
        return stored_value
    encrypted = base64.urlsafe_b64decode(stored_value[4:].encode("ascii"))
    key = _signing_key()
    stream = hashlib.sha256(key + b"token-enc").digest()
    raw = bytes(b ^ stream[i % len(stream)] for i, b in enumerate(encrypted))
    return raw.decode("utf-8")


def _sign_state(payload_dict):
    """Create an HMAC-signed OAuth state token."""
    raw = json.dumps(payload_dict, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(_signing_key(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_state(state_token):
    """Verify and decode an HMAC-signed OAuth state token."""
    try:
        b64, sig = state_token.split(".", 1)
        expected_sig = hmac.new(_signing_key(), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        return json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
    except Exception:
        return None


def build_auth_url(user_id, expected_gmail=""):
    """Build the Google OAuth 2.0 authorization URL for HR/Admin Gmail connection."""
    cfg = get_oauth_config()
    if not cfg["client_id"] or not cfg["client_secret"]:
        raise ValueError(
            "Google OAuth 2.0 is not configured. Add [google_oauth] client_id, "
            "client_secret, and redirect_uri in Streamlit Secrets."
        )

    state = _sign_state({
        "user_id": int(user_id),
        "expected_gmail": (expected_gmail or "").strip().lower(),
        "nonce": secrets.token_hex(8),
    })

    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": cfg["redirect_uri"],
        "response_type": "code",
        "scope": " ".join(GMAIL_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    if expected_gmail and expected_gmail.strip():
        params["login_hint"] = expected_gmail.strip().lower()

    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def exchange_code_for_tokens(code, state):
    """Exchange Google OAuth authorization code for tokens, validate HR Gmail, and save securely."""
    state_data = _verify_state(state)
    if not state_data:
        raise ValueError("Invalid or expired OAuth state. Please try connecting Gmail again.")

    user_id = state_data.get("user_id")
    expected_gmail = (state_data.get("expected_gmail") or "").strip().lower()

    cfg = get_oauth_config()
    token_resp = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "redirect_uri": cfg["redirect_uri"],
            "grant_type": "authorization_code",
        },
        timeout=15,
    )
    if token_resp.status_code != 200:
        raise ValueError(f"Google OAuth token exchange failed: {token_resp.text}")

    token_data = token_resp.json()
    access_token = token_data.get("access_token")
    refresh_token = token_data.get("refresh_token")
    expires_in = int(token_data.get("expires_in", 3600))
    scope = token_data.get("scope", " ".join(GMAIL_SCOPES))

    if not access_token:
        raise ValueError("Google OAuth did not return an access token.")

    userinfo_resp = requests.get(
        GOOGLE_USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=15,
    )
    if userinfo_resp.status_code != 200:
        raise ValueError("Unable to verify Google account email address.")

    userinfo = userinfo_resp.json()
    gmail_address = str(userinfo.get("email", "")).strip().lower()
    if not gmail_address or not userinfo.get("verified_email", False):
        raise ValueError("Google account email is not verified.")

    with closing(get_connection()) as connection:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT role, company_gmail FROM users WHERE user_id = ?",
            (user_id,),
        )
        user_row = cursor.fetchone()
        if not user_row or user_row[0] not in ("Admin", "HR"):
            raise ValueError("Only authorized Admin/HR accounts can connect company Gmail.")

        stored_company_gmail = (user_row[1] or "").strip().lower()
        target_gmail = expected_gmail or stored_company_gmail
        if target_gmail and gmail_address != target_gmail:
            raise ValueError(
                f"Authenticated Gmail ({gmail_address}) does not match the authorized "
                f"Company Gmail ID ({target_gmail})."
            )

        cursor.execute(
            "SELECT 1 FROM employees WHERE LOWER(email) = ?",
            (gmail_address,),
        )
        if cursor.fetchone() is not None:
            raise ValueError(
                "An employee's email address cannot be connected as the HR/Admin Gmail."
            )

        expiry_iso = (
            datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        ).isoformat()

        cursor.execute(
            "SELECT refresh_token FROM hr_gmail_tokens WHERE user_id = ?",
            (user_id,),
        )
        existing = cursor.fetchone()
        encrypted_access = _encrypt_token(access_token)
        encrypted_refresh = (
            _encrypt_token(refresh_token)
            if refresh_token
            else (existing[0] if existing else None)
        )

        cursor.execute(
            """
            INSERT INTO hr_gmail_tokens
                (user_id, gmail_address, access_token, refresh_token, token_expiry, scope, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                gmail_address = excluded.gmail_address,
                access_token = excluded.access_token,
                refresh_token = COALESCE(excluded.refresh_token, hr_gmail_tokens.refresh_token),
                token_expiry = excluded.token_expiry,
                scope = excluded.scope,
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, gmail_address, encrypted_access, encrypted_refresh, expiry_iso, scope),
        )

        if not stored_company_gmail:
            cursor.execute(
                "UPDATE users SET company_gmail = ? WHERE user_id = ?",
                (gmail_address, user_id),
            )

        connection.commit()

    return gmail_address


def get_connected_gmail(user_id):
    """Return connected Gmail metadata for an HR/Admin user, or None."""
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT gmail_address, updated_at
            FROM hr_gmail_tokens
            WHERE user_id = ?
            """,
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None
        return {
            "gmail_address": row[0],
            "updated_at": row[1],
            "connected": True,
        }


def get_active_hr_gmail():
    """Return the active HR/Admin notification Gmail address (no tokens exposed)."""
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT t.gmail_address
            FROM hr_gmail_tokens t
            JOIN users u ON t.user_id = u.user_id
            WHERE u.role IN ('Admin', 'HR')
            ORDER BY t.updated_at DESC
            LIMIT 1
            """
        )
        row = cursor.fetchone()
        return row[0] if row else None


def disconnect_gmail(user_id):
    """Remove stored Gmail OAuth tokens for a user."""
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute("DELETE FROM hr_gmail_tokens WHERE user_id = ?", (user_id,))
        connection.commit()


def _get_valid_access_token(user_id):
    """Return a valid Gmail OAuth access token, refreshing if needed."""
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT access_token, refresh_token, token_expiry
            FROM hr_gmail_tokens
            WHERE user_id = ?
            """,
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            raise ValueError("Company Gmail is not connected.")

        access_token = _decrypt_token(row[0])
        refresh_token = _decrypt_token(row[1])
        expiry_str = row[2]

    needs_refresh = True
    if expiry_str:
        try:
            expiry_dt = datetime.fromisoformat(expiry_str)
            if expiry_dt.tzinfo is None:
                expiry_dt = expiry_dt.replace(tzinfo=timezone.utc)
            needs_refresh = datetime.now(timezone.utc) >= (expiry_dt - timedelta(seconds=60))
        except ValueError:
            needs_refresh = True

    if not needs_refresh and access_token:
        return access_token

    if not refresh_token:
        raise ValueError("Gmail session expired. Please reconnect your Company Gmail.")

    cfg = get_oauth_config()
    resp = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=15,
    )
    if resp.status_code != 200:
        raise ValueError("Failed to refresh Gmail token. Please reconnect your Company Gmail.")

    data = resp.json()
    new_access_token = data.get("access_token")
    expires_in = int(data.get("expires_in", 3600))
    new_expiry = (datetime.now(timezone.utc) + timedelta(seconds=expires_in)).isoformat()

    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE hr_gmail_tokens
            SET access_token = ?, token_expiry = ?, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (_encrypt_token(new_access_token), new_expiry, user_id),
        )
        connection.commit()

    return new_access_token


def _extract_plain_body(payload):
    """Extract plain-text body from a Gmail message payload."""
    if not payload:
        return ""
    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data")
    if mime_type == "text/plain" and body_data:
        return base64.urlsafe_b64decode(body_data.encode("ascii")).decode("utf-8", errors="replace")

    for part in payload.get("parts", []):
        text = _extract_plain_body(part)
        if text:
            return text
    return ""


def _parse_leave_email(subject, body):
    """Parse leave_type, start_date, end_date, and reason from an email."""
    combined = f"{subject}\n{body}"
    leave_type = "Casual Leave"
    for candidate in Leave.LEAVE_TYPES:
        if candidate.lower() in combined.lower():
            leave_type = candidate
            break

    dates = re.findall(r"\b(\d{4}-\d{2}-\d{2})\b", combined)
    today_iso = datetime.now().date().isoformat()
    start_date = dates[0] if len(dates) >= 1 else today_iso
    end_date = dates[1] if len(dates) >= 2 else start_date

    reason_match = re.search(r"(?i)reason\s*:\s*(.+)", body or "")
    if reason_match:
        reason = reason_match.group(1).strip()
    else:
        reason = (body or subject or "Leave requested via email").strip()
    reason = reason[:400] if reason else "Leave requested via email"

    return leave_type, start_date, end_date, reason


def sync_leave_requests_from_gmail(user_id, max_results=20):
    """Fetch unread/recent leave request emails from HR Gmail and add as Pending leaves."""
    access_token = _get_valid_access_token(user_id)
    headers = {"Authorization": f"Bearer {access_token}"}

    list_resp = requests.get(
        f"{GMAIL_API_BASE}/messages",
        headers=headers,
        params={"q": "in:inbox newer_than:30d leave", "maxResults": max_results},
        timeout=15,
    )
    if list_resp.status_code != 200:
        raise ValueError(f"Gmail API error: {list_resp.text}")

    messages = list_resp.json().get("messages", [])
    leave_model = Leave()
    summary = {"checked": len(messages), "imported": 0, "skipped": 0, "errors": []}

    for msg_meta in messages:
        msg_id = msg_meta["id"]
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT 1 FROM processed_gmail_messages WHERE message_id = ?",
                (msg_id,),
            )
            if cursor.fetchone() is not None:
                summary["skipped"] += 1
                continue

        msg_resp = requests.get(
            f"{GMAIL_API_BASE}/messages/{msg_id}",
            headers=headers,
            params={"format": "full"},
            timeout=15,
        )
        if msg_resp.status_code != 200:
            summary["skipped"] += 1
            continue

        msg_data = msg_resp.json()
        payload = msg_data.get("payload", {})
        hdrs = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
        _, sender_email = parseaddr(hdrs.get("from", ""))
        sender_email = sender_email.strip().lower()
        subject = hdrs.get("subject", "")
        body = _extract_plain_body(payload) or msg_data.get("snippet", "")

        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT employee_id
                FROM employees
                WHERE LOWER(email) = ?
                AND employment_status = 'Active'
                """,
                (sender_email,),
            )
            emp_row = cursor.fetchone()

        if not emp_row:
            summary["skipped"] += 1
            continue

        employee_id = emp_row[0]
        leave_type, start_date, end_date, reason = _parse_leave_email(subject, body)

        try:
            leave_id = leave_model.apply_leave(
                employee_id, leave_type, start_date, end_date, reason
            )
            with closing(get_connection()) as connection:
                cursor = connection.cursor()
                cursor.execute(
                    """
                    INSERT INTO processed_gmail_messages (message_id, leave_id, sender_email)
                    VALUES (?, ?, ?)
                    """,
                    (msg_id, leave_id, sender_email),
                )
                connection.commit()
            summary["imported"] += 1
        except ValueError as err:
            summary["errors"].append(f"{sender_email}: {err}")
            with closing(get_connection()) as connection:
                cursor = connection.cursor()
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO processed_gmail_messages (message_id, leave_id, sender_email)
                    VALUES (?, NULL, ?)
                    """,
                    (msg_id, sender_email),
                )
                connection.commit()

    return summary


def send_leave_decision_email(
    user_id,
    employee_email,
    employee_name,
    leave_id,
    leave_type,
    start_date,
    end_date,
    decision,
):
    """Send an approval or rejection email notification to an employee via HR Gmail."""
    if not employee_email:
        return False

    access_token = _get_valid_access_token(user_id)
    connected = get_connected_gmail(user_id)
    from_email = connected["gmail_address"] if connected else "me"

    subject = f"WorkForce Pro: Leave Request LEAVE{leave_id:04d} {decision}"
    body = (
        f"Hello {employee_name},\n\n"
        f"Your {leave_type} request (LEAVE{leave_id:04d}) from {start_date} to {end_date} "
        f"has been {decision}.\n\n"
        f"Regards,\nHR Team · WorkForce Pro"
    )

    msg = MIMEText(body)
    msg["to"] = employee_email
    msg["from"] = from_email
    msg["subject"] = subject

    raw_message = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    resp = requests.post(
        f"{GMAIL_API_BASE}/messages/send",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"raw": raw_message},
        timeout=15,
    )
    return resp.status_code in (200, 202)
