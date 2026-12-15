
import hashlib
import secrets
import hmac
import sqlite3
from contextlib import closing

from database import get_connection


# Password hashing configuration
ITERATIONS = 600000

ALLOWED_ROLES = ("Admin", "HR", "Manager", "Team Leader", "Employee")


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


def create_user(
    username,
    password,
    role,
    employee_id=None,
    company_gmail=None,
    full_name=None,
    department_id=None,
    team_id=None,
):
    """Register a new application user."""

    username = username.strip()

    if not username or len(username) > 50:
        raise ValueError("Username must contain 1-50 characters.")

    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")

    if role not in ALLOWED_ROLES:
        raise ValueError("Invalid user role.")

    normalized_gmail = company_gmail.strip().lower() if company_gmail and company_gmail.strip() else None
    normalized_name = full_name.strip() if full_name and full_name.strip() else None
    password_hash = hash_password(password)

    try:
        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO users
                (username, password_hash, role, employee_id, company_gmail, full_name, department_id, team_id, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                username,
                password_hash,
                role,
                employee_id,
                normalized_gmail,
                normalized_name,
                department_id,
                team_id,
            ))

            user_id = cursor.lastrowid
            connection.commit()

        return user_id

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
            SELECT user_id, username, password_hash, role, employee_id, company_gmail,
                   is_active, full_name, department_id, team_id
            FROM users
            WHERE username = ?
        """, (username.strip(),))

        user = cursor.fetchone()

        if user is None:
            return None

        (
            user_id,
            db_username,
            stored_hash,
            role,
            employee_id,
            stored_gmail,
            is_active,
            full_name,
            department_id,
            team_id,
        ) = user

        if not verify_password(password, stored_hash):
            return None

        if not is_active:
            raise ValueError("This user account has been deactivated. Contact Admin.")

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
            "full_name": full_name or db_username,
            "department_id": department_id,
            "team_id": team_id,
        }


def get_all_users():
    """Return all user accounts without exposing password hashes."""
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute("""
            SELECT u.user_id, u.username, u.full_name, u.role, u.is_active,
                   u.employee_id, u.department_id, u.team_id, u.company_gmail, u.created_at
            FROM users u
            ORDER BY u.user_id ASC
        """)
        return cursor.fetchall()


def get_users_by_role(role):
    """Return active users matching a role."""
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute("""
            SELECT user_id, username, COALESCE(full_name, username)
            FROM users
            WHERE role = ? AND is_active = 1
            ORDER BY username
        """, (role,))
        return cursor.fetchall()


def get_primary_admin_id():
    """Return the user_id of the founding/primary Admin (lowest active Admin user_id)."""
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT MIN(user_id) FROM users WHERE role = 'Admin' AND is_active = 1"
        )
        row = cursor.fetchone()
        return row[0] if row else None


def update_user_account(user_id, role, is_active, full_name=None, employee_id=None, department_id=None, team_id=None, company_gmail=None):
    """Update user role, active flag, and assignments."""
    if role not in ALLOWED_ROLES:
        raise ValueError("Invalid user role.")
    primary_id = get_primary_admin_id()
    if primary_id is not None and user_id == primary_id:
        if role != "Admin" or not is_active:
            raise ValueError("The Primary Admin account cannot be demoted or deactivated.")
    normalized_gmail = company_gmail.strip().lower() if company_gmail and company_gmail.strip() else None
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute("""
            UPDATE users
            SET role = ?, is_active = ?, full_name = ?, employee_id = ?,
                department_id = ?, team_id = ?, company_gmail = ?
            WHERE user_id = ?
        """, (role, 1 if is_active else 0, full_name, employee_id, department_id, team_id, normalized_gmail, user_id))
        connection.commit()
        return cursor.rowcount > 0


def delete_user_account(user_id, actor_user_id):
    """Permanently delete a non-primary user account (e.g. fired HR or secondary Admin)."""
    primary_id = get_primary_admin_id()
    if user_id == primary_id:
        raise ValueError("The Primary Admin account cannot be deleted.")
    if user_id == actor_user_id:
        raise ValueError("You cannot delete your own currently logged-in account.")
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute("DELETE FROM hr_gmail_tokens WHERE user_id = ?", (user_id,))
        cursor.execute("DELETE FROM notifications WHERE recipient_user_id = ?", (user_id,))
        cursor.execute("DELETE FROM task_updates WHERE user_id = ?", (user_id,))
        cursor.execute("DELETE FROM audit_logs WHERE user_id = ?", (user_id,))
        cursor.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        deleted = cursor.rowcount > 0
        connection.commit()
        return deleted


def reset_user_password(user_id, new_password):
    """Reset a user's password securely."""
    if len(new_password) < 8:
        raise ValueError("Password must contain at least 8 characters.")
    password_hash = hash_password(new_password)
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE users SET password_hash = ? WHERE user_id = ?",
            (password_hash, user_id),
        )
        connection.commit()
        return cursor.rowcount > 0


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

