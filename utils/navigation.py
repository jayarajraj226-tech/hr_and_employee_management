import streamlit as st

from utils.authentication import logout


def get_navigation_pages(role):
    """Return role-filtered st.Page sections for clean top navigation."""
    role = str(role or "Employee").strip()

    if role == "Employee":
        return [
            st.Page(
                "app_pages/5_Leave_Management.py",
                title="Leave",
                icon=":material/event_note:",
                default=True,
                help="Submit leave requests and check whether your leave has been approved or rejected.",
            )
        ]

    dashboard = st.Page(
        "app_pages/1_Dashboard.py",
        title="Dashboard",
        icon=":material/dashboard:",
        default=True,
        help="Company overview: headcount KPIs, attendance trends, pending approvals, and recent activity.",
    )

    people_pages = [
        st.Page(
            "app_pages/2_Employee_Management.py",
            title="Employees",
            icon=":material/group:",
            help="Add, search, update, and manage employee records.",
        ),
        st.Page(
            "app_pages/3_Department_Management.py",
            title="Departments",
            icon=":material/apartment:",
            help="Create, edit, and organize company departments.",
        ),
        st.Page(
            "app_pages/7_Performance_Management.py",
            title="Performance",
            icon=":material/trending_up:",
            help="Record and review employee performance ratings and feedback.",
        ),
    ]

    operations_pages = [
        st.Page(
            "app_pages/4_Attendance_Management.py",
            title="Attendance",
            icon=":material/event_available:",
            help="Track daily check-ins, check-outs, and absences.",
        ),
        st.Page(
            "app_pages/5_Leave_Management.py",
            title="Leave",
            icon=":material/event_note:",
            help="Submit leave requests and approve or reject pending leave.",
        ),
        st.Page(
            "app_pages/6_Payroll_Management.py",
            title="Payroll",
            icon=":material/payments:",
            help="Calculate salaries, process monthly payroll, and update payment status.",
        ),
    ]

    insights_pages = [
        st.Page(
            "app_pages/8_Reports_Analytics.py",
            title="Reports",
            icon=":material/analytics:",
            help="Explore workforce, attendance, leave, payroll, and performance analytics.",
        ),
    ]

    if role == "Admin":
        insights_pages.append(
            st.Page(
                "app_pages/9_Database_Backup.py",
                title="Backup",
                icon=":material/backup:",
                help="Create and manage SQLite database backups.",
            )
        )

    return {
        "": [dashboard],
        "People": people_pages,
        "Operations": operations_pages,
        "Insights": insights_pages,
    }


def render_top_user_bar(user):
    """Render a compact, non-clipping brand and user action bar."""
    role = str(user.get("role", "Employee")).strip()
    username = str(user.get("username", "User"))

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
            st.badge("HR Suite", color="violet")

        with st.container(
            horizontal=True,
            vertical_alignment="center",
            width="content",
            gap="small",
        ):
            st.badge(
                f"{username} · {role}",
                icon=":material/account_circle:",
                color="blue",
            )
            if st.button("Sign out", icon=":material/logout:", type="secondary"):
                logout()
