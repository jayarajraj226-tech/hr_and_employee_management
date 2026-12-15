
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


def create_user(username, password, role, employee_id=None, company_gmail=None):
    """Register a new application user."""

    username = username.strip()

    if not username or len(username) > 50:
        raise ValueError("Username must contain 1-50 characters.")

    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")

    if role not in ALLOWED_ROLES:
        raise ValueError("Invalid user role.")

    normalized_gmail = company_gmail.strip().lower() if company_gmail and company_gmail.strip() else None
    password_hash = hash_password(password)

    try:
        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO users
                (username, password_hash, role, employee_id, company_gmail)
                VALUES (?, ?, ?, ?, ?)
            """, (username, password_hash, role, employee_id, normalized_gmail))

            connection.commit()

        return True

    except sqlite3.IntegrityError:
        raise ValueError("Username already exists.")


def register_employee_user(email, username, password):
    """Register an Employee user account linked to an active employee email."""
    email = email.strip().lower()
    if not email:
        raise ValueError("Work email is required.")

    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute("""
            SELECT employee_id, first_name, last_name
            FROM employees
            WHERE LOWER(email) = ?
            AND employment_status = 'Active'
        """, (email,))
        employee = cursor.fetchone()

        if employee is None:
            raise ValueError(
                "No active employee record found for this email. "
                "Ask HR/Admin to add your employee profile first."
            )

        employee_id = employee[0]
        cursor.execute("""
            SELECT user_id FROM users
            WHERE employee_id = ?
        """, (employee_id,))
        if cursor.fetchone() is not None:
            raise ValueError("An account is already registered for this employee.")

    create_user(username, password, "Employee", employee_id=employee_id)
    return employee_id


def _is_employee_email(cursor, email):
    """Return True if the given email belongs to an employee record."""
    cursor.execute(
        "SELECT 1 FROM employees WHERE LOWER(email) = ?",
        (email.strip().lower(),),
    )
    return cursor.fetchone() is not None


def authenticate_user(username, password, company_gmail=None):
    """Authenticate user login credentials and validate HR/Admin company Gmail."""

    with closing(get_connection()) as connection:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT user_id, username, password_hash, role, employee_id, company_gmail
            FROM users
            WHERE username = ?
        """, (username.strip(),))

        user = cursor.fetchone()

        if user is None:
            return None

        user_id, db_username, stored_hash, role, employee_id, stored_gmail = user

        if not verify_password(password, stored_hash):
            return None

        provided_gmail = (
            company_gmail.strip().lower()
            if company_gmail and company_gmail.strip()
            else None
        )

        if role in ("Admin", "HR") and provided_gmail:
            if "@" not in provided_gmail or "." not in provided_gmail.split("@")[-1]:
                raise ValueError("Please enter a valid Company Gmail ID.")

            if _is_employee_email(cursor, provided_gmail):
                raise ValueError(
                    "Employee email addresses cannot be used as the HR/Admin Company Gmail."
                )

            if stored_gmail and stored_gmail.lower() != provided_gmail:
                raise ValueError(
                    "Company Gmail ID does not match the authorized HR/Admin Gmail account."
                )

            if not stored_gmail:
                cursor.execute(
                    "UPDATE users SET company_gmail = ? WHERE user_id = ?",
                    (provided_gmail, user_id),
                )
                connection.commit()
                stored_gmail = provided_gmail

        return {
            "user_id": user_id,
            "username": db_username,
            "role": role,
            "employee_id": employee_id,
            "company_gmail": stored_gmail,
        }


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

