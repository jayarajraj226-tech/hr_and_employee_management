
import hashlib
import secrets
import hmac
import sqlite3
from contextlib import closing

from database import get_connection


# Password hashing configuration
ITERATIONS = 600000

ALLOWED_ROLES = ("Admin", "HR", "Employee")


def hash_password(password):
    """Convert plain password into a secure hash."""

    salt = secrets.token_hex(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        ITERATIONS
    )

    return f"{salt}${password_hash.hex()}"


def verify_password(password, stored_hash):
    """Verify entered password against stored hash."""

    try:
        salt, original_hash = stored_hash.split("$", 1)

        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            ITERATIONS
        )

        return hmac.compare_digest(
            new_hash.hex(),
            original_hash
        )

    except (ValueError, AttributeError):
        return False


def create_user(username, password, role):
    """Register a new application user."""

    username = username.strip()

    if not username or len(username) > 50:
        raise ValueError("Username must contain 1-50 characters.")

    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")

    if role not in ALLOWED_ROLES:
        raise ValueError("Invalid user role.")

    password_hash = hash_password(password)

    try:
        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO users
                (username, password_hash, role)
                VALUES (?, ?, ?)
            """, (username, password_hash, role))

            connection.commit()

        return True

    except sqlite3.IntegrityError:
        raise ValueError("Username already exists.")


def authenticate_user(username, password):
    """Authenticate user login credentials."""

    with closing(get_connection()) as connection:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT user_id, username, password_hash, role
            FROM users
            WHERE username = ?
        """, (username.strip(),))

        user = cursor.fetchone()

    if user is None:
        return None

    user_id, username, stored_hash, role = user

    if verify_password(password, stored_hash):

        return {
            "user_id": user_id,
            "username": username,
            "role": role
        }

    return None


def require_login():
    """Check whether a user is logged in."""

    import streamlit as st

    if "user" not in st.session_state:
        st.warning("Please log in to continue.")
        st.switch_page("app.py")

    return st.session_state["user"]


def require_role(allowed_roles):
    """Check whether logged-in user has permission."""

    import streamlit as st

    user = require_login()

    if user["role"] not in allowed_roles:
        st.error("Access denied. You don't have permission.")
        st.stop()

    return user


def logout():
    """Clear user session."""

    import streamlit as st

    st.session_state.pop("user", None)
    st.rerun()

