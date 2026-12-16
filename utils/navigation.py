import streamlit as st

from models.notification import Notification
from utils.authentication import logout
from utils.ui import inject_heroic_button_css, render_heroic_fx


def get_navigation_pages(role):
    """Return role-filtered st.Page sections for clean top navigation."""
    role = str(role or "Employee").strip()

    dashboard = st.Page(
        "app_pages/1_Dashboard.py",
        title="Dashboard",
        icon=":material/dashboard:",
        default=True,
        help="Role-specific workspace overview.",
    )
    attendance = st.Page(
        "app_pages/4_Attendance_Management.py",
        title="Attendance",
        icon=":material/event_available:",
        help="Daily check-in/out, 8-hour tracking, and attendance reports.",
    )
    leave = st.Page(
        "app_pages/5_Leave_Management.py",
        title="Leave",
        icon=":material/event_note:",
        help="Submit leave requests, track balances, and manage approvals.",
    )
    tasks = st.Page(
        "app_pages/11_Task_Management.py",
        title="My Tasks" if role == "Employee" else "Tasks",
        icon=":material/task_alt:",
        help="View, assign, and update tasks and deadlines.",
    )
    notifications = st.Page(
        "app_pages/14_Notifications.py",
        title="Notifications",
        icon=":material/notifications:",
        help="In-app alerts for tasks, leaves, attendance, and reviews.",
    )

    if role == "Employee":
        return [dashboard, attendance, leave, tasks, notifications]

    performance = st.Page(
        "app_pages/7_Performance_Management.py",
        title="Performance",
        icon=":material/trending_up:",
        help="5-criteria employee performance evaluations and history.",
    )

    if role in ("Team Leader", "Manager"):
        return {
            "": [dashboard],
            "Team & Tasks": [tasks, performance],
            "Attendance & Leave": [attendance, leave],
            "Alerts": [notifications],
        }

    # HR & Admin
    people_pages = [
        st.Page("app_pages/2_Employee_Management.py", title="Employees", icon=":material/group:"),
        st.Page("app_pages/3_Department_Management.py", title="Departments", icon=":material/apartment:"),
        st.Page("app_pages/10_Team_Management.py", title="Teams", icon=":material/groups:"),
        performance,
    ]
    operations_pages = [
        attendance,
        leave,
        tasks,
        st.Page("app_pages/6_Payroll_Management.py", title="Payroll", icon=":material/payments:"),
    ]
    insights_pages = [
        st.Page("app_pages/13_Employee_Activity_Reports.py", title="Activity Reports", icon=":material/monitoring:"),
        st.Page("app_pages/8_Reports_Analytics.py", title="Analytics", icon=":material/analytics:"),
        notifications,
    ]

    sections = {
        "": [dashboard],
        "People": people_pages,
        "Operations": operations_pages,
        "Insights": insights_pages,
    }

    if role == "Admin":
        sections["Admin"] = [
            st.Page("app_pages/12_User_Management.py", title="Users & Settings", icon=":material/admin_panel_settings:"),
            st.Page("app_pages/9_Database_Backup.py", title="Backup", icon=":material/backup:"),
            st.Page("app_pages/15_Audit_Logs.py", title="Audit Logs", icon=":material/policy:"),
        ]

    return sections


def render_top_user_bar(user):
    """Render a compact, non-clipping brand, alert count, and user action bar."""
    inject_heroic_button_css()
    render_heroic_fx()
    role = str(user.get("role", "Employee")).strip()
    username = str(user.get("username", "User"))
    unread = Notification.get_unread_count(user["user_id"])

    with st.container(
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
    ):
        with st.container(
            horizontal=True,
            vertical_alignment="center",
            width="content",
            gap="small",
        ):
            st.markdown("**:violet[:material/workspaces:] WorkForce Pro**")
            st.badge("Workspace", color="violet")

        with st.container(
            horizontal=True,
            vertical_alignment="center",
            width="content",
            gap="small",
        ):
            if unread > 0:
                st.badge(f"{unread} unread", icon=":material/notifications_active:", color="orange")
            st.badge(
                f"{username} · {role}",
                icon=":material/account_circle:",
                color="blue",
            )
            if st.button("Sign out", icon=":material/logout:", type="secondary"):
                logout()
