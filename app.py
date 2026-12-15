import streamlit as st

from config import APP_NAME
from database import create_tables, get_connection
from utils.authentication import (
    authenticate_user,
    create_user,
    register_employee_user,
)
from utils.navigation import (
    get_navigation_pages,
    render_top_user_bar,
)


st.set_page_config(
    page_icon=":material/workspaces:",
    layout="wide",
)


@st.cache_resource
def init_db():
    create_tables()
    ensure_admin_from_secrets()


def admin_exists():
    """Return True if at least one Admin account is registered."""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE role = 'Admin'
        """)
        result = cursor.fetchone()
        return result[0] > 0
    finally:
        connection.close()


def ensure_admin_from_secrets():
    """Create initial Admin from Streamlit Secrets if configured and no Admin exists."""
    if admin_exists():
        return
    try:
        admin_cfg = st.secrets.get("admin")
    except Exception:
        return
    if not admin_cfg:
        return
    username = str(admin_cfg.get("username", "")).strip()
    password = str(admin_cfg.get("password", ""))
    if username and len(password) >= 8:
        try:
            create_user(username, password, "Admin")
        except ValueError:
            pass


init_db()


def _render_login_form():
    """Render the shared sign-in form."""
    st.subheader("Welcome back", anchor=False)
    st.caption("Sign in with your WorkForce Pro credentials.")

    with st.form("login_form"):
        username = st.text_input(
            "Username",
            placeholder="Enter your username",
        )
        password = st.text_input(
            "Password",
            type="password",
            placeholder="Enter your password",
        )
        submitted = st.form_submit_button(
            "Sign in",
            icon=":material/login:",
            type="primary",
            width="stretch",
        )

        if submitted:
            if not username.strip() or not password:
                st.error("Please enter username and password.")
            else:
                user = authenticate_user(username.strip(), password)
                if user:
                    st.session_state["user"] = user
                    st.rerun()
                else:
                    st.error("Invalid username or password.")


def _render_admin_registration_form():
    """Render initial Admin registration when no Admin exists yet."""
    st.subheader("Create first Admin account", anchor=False)
    st.warning(
        "Available only for initial system setup. Once an Admin is registered, "
        "public registration is automatically disabled.",
        icon=":material/shield_person:",
    )

    with st.form("admin_registration_form"):
        new_username = st.text_input(
            "Admin username",
            placeholder="Choose a username (min 3 characters)",
        )
        new_password = st.text_input(
            "Password",
            type="password",
            placeholder="Minimum 8 characters",
        )
        confirm_password = st.text_input(
            "Confirm password",
            type="password",
            placeholder="Re-enter your password",
        )
        register = st.form_submit_button(
            "Register Admin",
            icon=":material/person_add:",
            type="primary",
            width="stretch",
        )

        if register:
            if admin_exists():
                st.error("Admin registration is already closed.")
            elif not new_username.strip():
                st.error("Username is required.")
            elif len(new_username.strip()) < 3:
                st.error("Username must contain at least 3 characters.")
            elif len(new_password) < 8:
                st.error("Password must contain at least 8 characters.")
            elif new_password != confirm_password:
                st.error("Passwords do not match.")
            else:
                try:
                    create_user(new_username.strip(), new_password, "Admin")
                    st.success("Admin account registered successfully! You can now sign in.")
                except ValueError as error:
                    st.error(str(error))
                except Exception as error:
                    st.error(f"Registration failed: {error}")


def _render_employee_registration_form():
    """Render Employee self-registration linked to an active employee email."""
    st.subheader("Employee sign up", anchor=False)
    st.caption("Register using the work email added by HR/Admin to request leave and check approvals.")

    with st.form("employee_registration_form"):
        work_email = st.text_input(
            "Work email",
            placeholder="name@company.com",
        )
        new_username = st.text_input(
            "Username",
            placeholder="Choose a username (min 3 characters)",
        )
        new_password = st.text_input(
            "Password",
            type="password",
            placeholder="Minimum 8 characters",
        )
        confirm_password = st.text_input(
            "Confirm password",
            type="password",
            placeholder="Re-enter your password",
        )
        submitted = st.form_submit_button(
            "Register as Employee",
            icon=":material/person_add:",
            type="primary",
            width="stretch",
        )

        if submitted:
            if not work_email.strip():
                st.error("Work email is required.")
            elif not new_username.strip() or len(new_username.strip()) < 3:
                st.error("Username must contain at least 3 characters.")
            elif len(new_password) < 8:
                st.error("Password must contain at least 8 characters.")
            elif new_password != confirm_password:
                st.error("Passwords do not match.")
            else:
                try:
                    register_employee_user(
                        work_email.strip(),
                        new_username.strip(),
                        new_password,
                    )
                    st.success(
                        "Employee account created! Switch to Sign in to request leave and view approvals."
                    )
                except ValueError as error:
                    st.error(str(error))
                except Exception as error:
                    st.error(f"Registration failed: {error}")


def login_page():
    """Render the centered minimalist sign-in experience."""
    st.space("medium")
    _, center_col, _ = st.columns([1, 1.35, 1])

    with center_col:
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.title(f":violet[:material/workspaces:] {APP_NAME}", anchor=False)
            st.badge("HR Suite", color="violet")
        st.caption("Employee & HR Management System")
        st.space("small")

        with st.container(border=True):
            if admin_exists():
                login_tab, emp_tab = st.tabs(["Sign in", "Employee sign up"])
                with login_tab:
                    _render_login_form()
                with emp_tab:
                    _render_employee_registration_form()
            else:
                login_tab, emp_tab, register_tab = st.tabs(
                    ["Sign in", "Employee sign up", "Admin setup"]
                )
                with login_tab:
                    _render_login_form()
                with emp_tab:
                    _render_employee_registration_form()
                with register_tab:
                    _render_admin_registration_form()


if "user" in st.session_state:
    user = st.session_state["user"]
    pages = get_navigation_pages(user.get("role"))
    page = st.navigation(pages, position="top")
    render_top_user_bar(user)
    page.run()
else:
    login_page()
