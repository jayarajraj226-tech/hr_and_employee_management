from datetime import date, timedelta

import pandas as pd
import streamlit as st

from database import get_connection
from models.notification import Notification
from models.task import Task
from utils.demo_seed import seed_demo_workspace


@st.cache_data(ttl="1m", max_entries=50)
def fetch_all(query, params=()):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        conn.close()


@st.cache_data(ttl="1m", max_entries=10)
def get_admin_dashboard_data():
    today = date.today()
    first_day = today.replace(day=1)
    last_30_days = today - timedelta(days=30)

    conn = get_connection()
    try:
        cursor = conn.cursor()
        employee = cursor.execute("""
            SELECT COUNT(*),
                   COALESCE(SUM(CASE WHEN employment_status = 'Active' THEN 1 ELSE 0 END), 0)
            FROM employees
        """).fetchone()
        new_hires = cursor.execute(
            "SELECT COUNT(*) FROM employees WHERE joining_date BETWEEN ? AND ?",
            (last_30_days.isoformat(), today.isoformat()),
        ).fetchone()
        pending_leaves = cursor.execute("SELECT COUNT(*) FROM leaves WHERE status = 'Pending'").fetchone()
        department_count = cursor.execute("SELECT COUNT(*) FROM departments").fetchone()
        attendance = cursor.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN status = 'Late' THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END), 0)
            FROM attendance
            WHERE attendance_date = ?
            """,
            (today.isoformat(),),
        ).fetchone()
        payroll = cursor.execute(
            "SELECT COALESCE(SUM(net_salary), 0) FROM payroll WHERE salary_month = ?",
            (first_day.isoformat(),),
        ).fetchone()
    finally:
        conn.close()

    return {
        "total": employee[0] or 0,
        "active": employee[1] or 0,
        "new_hires": new_hires[0] or 0,
        "pending_leaves": pending_leaves[0] or 0,
        "departments": department_count[0] or 0,
        "present": attendance[0] or 0,
        "late": attendance[1] or 0,
        "absent": attendance[2] or 0,
        "payroll": payroll[0] or 0,
    }


def render_admin_dashboard(user):
    """Render the executive Admin company workspace dashboard."""
    st.title("Admin dashboard", icon=":material/dashboard:", anchor=False)
    st.caption(
        f"Welcome back, **{user['username']}** · Company overview for "
        f"{date.today().strftime('%d %B %Y')}"
    )

    data = get_admin_dashboard_data()
    if data["total"] == 0:
        with st.container(border=True):
            with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
                st.info(
                    "Your cloud workspace has no employees yet. Load sample Manager, Team Leader, "
                    "Employee, Attendance, Leave, Task, and Performance data in one click.",
                    icon=":material/rocket_launch:",
                )
                if st.button("Load sample demo data", icon=":material/dataset:", type="primary"):
                    seed_demo_workspace(actor_user_id=user["user_id"])
                    st.cache_data.clear()
                    st.success("Sample workspace data loaded!")
                    st.rerun()
    t_total, t_assigned, t_prog, t_done, t_overdue = Task().get_task_summary()
    unread = Notification.get_unread_count(user["user_id"])

    with st.grid(4, gap="medium"):
        st.metric(":violet[:material/group:] Total employees", data["total"], border=True, height="stretch")
        st.metric(":blue[:material/person_add:] New hires (30 days)", data["new_hires"], border=True, height="stretch")
        st.metric(":orange[:material/pending_actions:] Pending approvals", data["pending_leaves"], border=True, height="stretch")
        st.metric(":green[:material/apartment:] Departments", data["departments"], border=True, height="stretch")

    st.space("small")
    left, right = st.columns([1.25, 1], gap="medium")

    with left:
        with st.container(border=True, height="stretch"):
            st.subheader("Attendance overview", icon=":material/bar_chart:", anchor=False)
            st.caption("Last 6 recorded months across Present, Late, and Absent")
            attendance_data = fetch_all("""
                SELECT
                    strftime('%Y-%m', attendance_date),
                    SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Late' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END)
                FROM attendance
                GROUP BY strftime('%Y-%m', attendance_date)
                ORDER BY strftime('%Y-%m', attendance_date) DESC
                LIMIT 6
            """)
            attendance_data = list(reversed(attendance_data))
            if attendance_data:
                attendance_df = pd.DataFrame(attendance_data, columns=["Month", "Present", "Late", "Absent"])
                attendance_df["Month"] = attendance_df["Month"].astype(str)
                st.echarts_chart(
                    {
                        "legend": {"top": 0},
                        "tooltip": {"trigger": "axis"},
                        "grid": {"left": "3%", "right": "3%", "bottom": "6%", "containLabel": True},
                        "dataset": {"source": attendance_df},
                        "xAxis": {"type": "category"},
                        "yAxis": {"type": "value", "minInterval": 1},
                        "series": [
                            {"type": "bar", "name": "Present", "itemStyle": {"color": "#34D399"}, "encode": {"x": "Month", "y": "Present"}},
                            {"type": "bar", "name": "Late", "itemStyle": {"color": "#FB923C"}, "encode": {"x": "Month", "y": "Late"}},
                            {"type": "bar", "name": "Absent", "itemStyle": {"color": "#F87171"}, "encode": {"x": "Month", "y": "Absent"}},
                        ],
                    },
                    height=310,
                    alt="Monthly attendance overview comparing Present, Late, and Absent counts",
                )
            else:
                st.info("No attendance records available yet.", icon=":material/info:")

    with right:
        with st.container(border=True, height="stretch"):
            st.subheader("Department performance", icon=":material/apartment:", anchor=False)
            st.caption("Headcount distribution and average review ratings")
            department_data = fetch_all("""
                SELECT d.department_name, COUNT(DISTINCT e.employee_id), AVG(pr.overall_rating)
                FROM departments d
                LEFT JOIN employees e ON d.department_id = e.department_id
                LEFT JOIN performance_reviews pr ON e.employee_id = pr.employee_id
                GROUP BY d.department_id, d.department_name
                ORDER BY d.department_name
            """)
            if department_data:
                max_count = max([item[1] or 0 for item in department_data] + [1])
                for department, count, rating in department_data:
                    count = count or 0
                    ratio = min(max(count / max_count, 0.0), 1.0)
                    with st.container(border=True):
                        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
                            st.markdown(f"**{department}**")
                            if rating is not None:
                                st.badge(f"{rating:.1f} / 5", icon=":material/star:", color="violet")
                            else:
                                st.badge("No reviews", color="gray")
                        st.progress(ratio, text=f"{count} employee{'s' if count != 1 else ''}")
            else:
                st.info("No department records available yet.", icon=":material/info:")

    st.space("small")
    left, right = st.columns(2, gap="medium")

    with left:
        with st.container(border=True, height="stretch"):
            st.subheader("Pending approvals", icon=":material/approval:", anchor=False)
            pending_data = fetch_all("""
                SELECT l.leave_id, e.first_name, e.last_name, l.leave_type, l.start_date, l.end_date
                FROM leaves l
                JOIN employees e ON l.employee_id = e.employee_id
                WHERE l.status = 'Pending'
                ORDER BY l.applied_at DESC
                LIMIT 5
            """)
            if pending_data:
                for leave_id, first, last, leave_type, start, end in pending_data:
                    with st.container(border=True):
                        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
                            st.markdown(f"**{first} {last}**")
                            st.badge(f"{leave_type} Leave", color="orange")
                        st.caption(f"{start} to {end} · Request #{leave_id}")
                st.space("stretch")
                st.page_link("app_pages/5_Leave_Management.py", label="Manage leave requests", icon=":material/arrow_forward:")
            else:
                st.success("All caught up — no pending leave approvals.", icon=":material/check_circle:")

    with right:
        with st.container(border=True, height="stretch"):
            st.subheader("Admin workspace & recent activity", icon=":material/admin_panel_settings:", anchor=False)
            with st.grid(2, gap="small"):
                st.metric("Open / Overdue tasks", f"{t_assigned + t_prog} / {t_overdue}", border=True)
                st.metric("Unread alerts", unread, border=True)
            st.page_link("app_pages/12_User_Management.py", label="User & Role Management & Settings", icon=":material/manage_accounts:")
            st.page_link("app_pages/10_Team_Management.py", label="Team Management & Leadership", icon=":material/groups:")
            st.page_link("app_pages/13_Employee_Activity_Reports.py", label="Employee Activity & Productivity Report", icon=":material/monitoring:")
            st.page_link("app_pages/15_Audit_Logs.py", label="Security Audit Logs", icon=":material/policy:")

    st.space("small")
    st.subheader("Today's workforce summary", icon=":material/today:", anchor=False)
    with st.grid(4, gap="medium"):
        st.metric(":blue[:material/badge:] Active employees", data["active"], border=True, height="stretch")
        st.metric(":green[:material/check_circle:] Present today", data["present"], border=True, height="stretch")
        st.metric(":orange[:material/schedule:] Late today", data["late"], border=True, height="stretch")
        st.metric(":red[:material/cancel:] Absent today", data["absent"], border=True, height="stretch")
