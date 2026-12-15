import streamlit as st

from config import APP_NAME
from database import create_tables, get_connection
from utils.authentication import (
    authenticate_user,
    create_user,
    register_employee_user,
)
from utils.gmail_service import (
    build_auth_url,
    exchange_code_for_tokens,
    get_active_hr_gmail,
    get_connected_gmail,
    is_oauth_configured,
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
    company_gmail = str(admin_cfg.get("company_gmail", "")).strip() or None
    if username and len(password) >= 8:
        try:
            create_user(username, password, "Admin", company_gmail=company_gmail)
        except ValueError:
            pass


init_db()


def _handle_gmail_oauth_callback():
    """Process Google OAuth 2.0 redirect callback if code and state are present."""
    if "code" in st.query_params and "state" in st.query_params:
        code = st.query_params["code"]
        state = st.query_params["state"]
        try:
            gmail = exchange_code_for_tokens(code, state)
            st.session_state["gmail_flash"] = (
                "success",
                f"Company Gmail connected & verified: {gmail}",
            )
        except Exception as error:
            st.session_state["gmail_flash"] = (
                "error",
                f"Gmail verification failed: {error}",
            )
        finally:
            st.query_params.clear()
        st.rerun()


_handle_gmail_oauth_callback()


def _render_login_form():
    """Render the shared sign-in form with Company Gmail ID & OAuth status."""
    st.subheader("Welcome back", anchor=False)
    st.caption("Sign in with your WorkForce Pro credentials.")

    if "gmail_flash" in st.session_state:
        level, msg = st.session_state.pop("gmail_flash")
        if level == "success":
            st.success(msg, icon=":material/check_circle:")
        else:
            st.error(msg, icon=":material/error:")

    active_gmail = get_active_hr_gmail()
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.caption("HR Company Gmail:")
        if active_gmail:
            st.badge(f"Connected · {active_gmail}", icon=":material/verified:", color="green")
        else:
            st.badge("Not connected", icon=":material/link_off:", color="orange")

    portal = st.segmented_control(
        "Login portal",
        ["All", "Admin / HR", "Manager / TL", "Employee"],
        default="All",
        required=True,
    )

    with st.form("login_form"):
        username = st.text_input(
            "Username" if portal == "Employee" else "Admin Name / Username",
            placeholder="Enter your username",
        )
        company_gmail = ""
        if portal in ("All", "Admin / HR"):
            company_gmail = st.text_input(
                "Company Gmail ID",
                value=active_gmail or "",
                placeholder="hr@company.com (optional, for HR/Admin Gmail sync)",
            )
        password = st.text_input(
            "Password",
            type="password",
            placeholder="Enter your password",
        )
        if portal in ("All", "Admin / HR"):
            col_login, col_connect = st.columns(2)
            with col_login:
                submitted = st.form_submit_button(
                    "Login",
                    icon=":material/login:",
                    type="primary",
                    width="stretch",
                )
            with col_connect:
                verify_gmail = st.form_submit_button(
                    "Connect / Verify Gmail",
                    icon=":material/mark_email_read:",
                    width="stretch",
                )
        else:
            submitted = st.form_submit_button(
                "Login",
                icon=":material/login:",
                type="primary",
                width="stretch",
            )
            verify_gmail = False

        if submitted or verify_gmail:
            if not username.strip() or not password:
                st.error("Please enter Username and Password.")
            else:
                try:
                    user = authenticate_user(
                        username.strip(),
                        password,
                        company_gmail=company_gmail,
                    )
                    if user:
                        portal_roles = {
                            "All": None,
                            "Admin / HR": ("Admin", "HR"),
                            "Manager / TL": ("Manager", "Team Leader"),
                            "Employee": ("Employee",),
                        }
                        expected = portal_roles.get(portal)
                        if expected and user["role"] not in expected:
                            st.error(
                                f"Role mismatch: your account role is '{user['role']}', "
                                f"which cannot sign in via the '{portal}' portal."
                            )
                        elif verify_gmail:
                            if user["role"] not in ("Admin", "HR"):
                                st.error("Only authorized Admin/HR accounts can connect company Gmail.")
                            elif not company_gmail.strip():
                                st.error("Enter your Company Gmail ID to connect.")
                            else:
                                st.session_state["pending_gmail_connect"] = {
                                    "user_id": user["user_id"],
                                    "gmail": company_gmail.strip().lower(),
                                }
                                st.session_state["user"] = user
                        else:
                            st.session_state["user"] = user
                            st.rerun()
                    else:
                        st.error("Invalid username or password.")
                except ValueError as error:
                    st.error(str(error))

    pending = st.session_state.get("pending_gmail_connect")
    if pending:
        if is_oauth_configured():
            auth_url = build_auth_url(pending["user_id"], pending["gmail"])
            st.info(
                f"Click below to verify **{pending['gmail']}** with Google OAuth 2.0:",
                icon=":material/verified_user:",
            )
            st.link_button(
                "Continue with Google OAuth 2.0",
                auth_url,
                icon=":material/open_in_new:",
                type="primary",
                width="stretch",
            )
        else:
            st.warning(
                "Google OAuth 2.0 credentials are not configured yet in Streamlit Secrets "
                "([google_oauth]).",
                icon=":material/settings:",
            )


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
            "Admin Name",
            placeholder="Choose an admin username (min 3 characters)",
        )
        new_gmail = st.text_input(
            "Company Gmail ID",
            placeholder="hr@company.com",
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
            elif new_gmail.strip() and ("@" not in new_gmail or "." not in new_gmail.split("@")[-1]):
                st.error("Please enter a valid Company Gmail ID.")
            elif len(new_password) < 8:
                st.error("Password must contain at least 8 characters.")
            elif new_password != confirm_password:
                st.error("Passwords do not match.")
            else:
                try:
                    create_user(
                        new_username.strip(),
                        new_password,
                        "Admin",
                        company_gmail=new_gmail.strip() or None,
                    )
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
    page = st.navigation(
        [st.Page(login_page, title="Sign in", icon=":material/login:")],
        position="hidden",
    )
    page.run()
