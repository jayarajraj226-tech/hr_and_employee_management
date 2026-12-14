import streamlit as st
import pandas as pd

from datetime import date, timedelta

from database import get_connection
from utils.authentication import require_login


user = require_login()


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
def get_dashboard_data():
    today = date.today()
    first_day = today.replace(day=1)
    last_30_days = today - timedelta(days=30)

    conn = get_connection()
    try:
        cursor = conn.cursor()

        employee = cursor.execute("""
            SELECT
                COUNT(*),
                COALESCE(SUM(
                    CASE WHEN employment_status = 'Active'
                    THEN 1 ELSE 0 END
                ), 0)
            FROM employees
        """).fetchone()

        new_hires = cursor.execute("""
            SELECT COUNT(*)
            FROM employees
            WHERE joining_date BETWEEN ? AND ?
        """, (
            last_30_days.isoformat(),
            today.isoformat()
        )).fetchone()

        pending_leaves = cursor.execute("""
            SELECT COUNT(*)
            FROM leaves
            WHERE status = 'Pending'
        """).fetchone()

        department_count = cursor.execute("""
            SELECT COUNT(*)
            FROM departments
        """).fetchone()

        attendance = cursor.execute("""
            SELECT
                COALESCE(SUM(
                    CASE WHEN status = 'Present' THEN 1 ELSE 0 END
                ), 0),
                COALESCE(SUM(
                    CASE WHEN status = 'Late' THEN 1 ELSE 0 END
                ), 0),
                COALESCE(SUM(
                    CASE WHEN status = 'Absent' THEN 1 ELSE 0 END
                ), 0)
            FROM attendance
            WHERE attendance_date = ?
        """, (today.isoformat(),)).fetchone()

        payroll = cursor.execute("""
            SELECT COALESCE(SUM(net_salary), 0)
            FROM payroll
            WHERE salary_month = ?
        """, (first_day.isoformat(),)).fetchone()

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
        "payroll": payroll[0] or 0
    }


st.title("Dashboard", icon=":material/dashboard:", anchor=False)
st.caption(
    f"Welcome back, **{user['username']}** · Company overview for "
    f"{date.today().strftime('%d %B %Y')}"
)

try:
    data = get_dashboard_data()
except Exception as error:
    st.error(f"Unable to load dashboard data: {error}", icon=":material/error:")
    st.stop()


# ==========================================
# KPI CARDS
# ==========================================

with st.grid(4, gap="medium"):
    st.metric(
        ":violet[:material/group:] Total employees",
        data["total"],
        border=True,
        height="stretch",
    )
    st.metric(
        ":blue[:material/person_add:] New hires (30 days)",
        data["new_hires"],
        border=True,
        height="stretch",
    )
    st.metric(
        ":orange[:material/pending_actions:] Pending approvals",
        data["pending_leaves"],
        border=True,
        height="stretch",
    )
    st.metric(
        ":green[:material/apartment:] Departments",
        data["departments"],
        border=True,
        height="stretch",
    )

st.space("small")


# ==========================================
# ATTENDANCE & DEPARTMENT PERFORMANCE
# ==========================================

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
            attendance_df = pd.DataFrame(
                attendance_data,
                columns=["Month", "Present", "Late", "Absent"],
            )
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
                        {
                            "type": "bar",
                            "name": "Present",
                            "itemStyle": {"color": "#34D399"},
                            "encode": {"x": "Month", "y": "Present"},
                        },
                        {
                            "type": "bar",
                            "name": "Late",
                            "itemStyle": {"color": "#FB923C"},
                            "encode": {"x": "Month", "y": "Late"},
                        },
                        {
                            "type": "bar",
                            "name": "Absent",
                            "itemStyle": {"color": "#F87171"},
                            "encode": {"x": "Month", "y": "Absent"},
                        },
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
            SELECT
                d.department_name,
                COUNT(DISTINCT e.employee_id),
                AVG(p.rating)
            FROM departments d
            LEFT JOIN employees e
                ON d.department_id = e.department_id
            LEFT JOIN performance p
                ON e.employee_id = p.employee_id
            GROUP BY d.department_id, d.department_name
            ORDER BY d.department_name
        """)

        if department_data:
            max_count = max([item[1] or 0 for item in department_data] + [1])

            for department, count, rating in department_data:
                count = count or 0
                ratio = min(max(count / max_count, 0.0), 1.0)

                with st.container(border=True):
                    with st.container(
                        horizontal=True,
                        horizontal_alignment="distribute",
                        vertical_alignment="center",
                    ):
                        st.markdown(f"**{department}**")
                        if rating is not None:
                            st.badge(f"{rating:.1f} / 5", icon=":material/star:", color="violet")
                        else:
                            st.badge("No reviews", color="gray")

                    st.progress(ratio, text=f"{count} employee{'s' if count != 1 else ''}")
        else:
            st.info("No department records available yet.", icon=":material/info:")

st.space("small")


# ==========================================
# PENDING APPROVALS & RECENT ACTIVITIES
# ==========================================

left, right = st.columns(2, gap="medium")

with left:
    with st.container(border=True, height="stretch"):
        st.subheader("Pending approvals", icon=":material/approval:", anchor=False)

        pending_data = fetch_all("""
            SELECT
                l.leave_id,
                e.first_name,
                e.last_name,
                l.leave_type,
                l.start_date,
                l.end_date
            FROM leaves l
            JOIN employees e
                ON l.employee_id = e.employee_id
            WHERE l.status = 'Pending'
            ORDER BY l.applied_at DESC
            LIMIT 5
        """)

        if pending_data:
            for leave_id, first, last, leave_type, start, end in pending_data:
                with st.container(border=True):
                    with st.container(
                        horizontal=True,
                        horizontal_alignment="distribute",
                        vertical_alignment="center",
                    ):
                        st.markdown(f"**{first} {last}**")
                        st.badge(f"{leave_type} Leave", color="orange")
                    st.caption(f"{start} to {end} · Request #{leave_id}")

            st.space("stretch")
            st.page_link(
                "app_pages/5_Leave_Management.py",
                label="Manage leave requests",
                icon=":material/arrow_forward:",
            )
        else:
            st.success("All caught up — no pending leave approvals.", icon=":material/check_circle:")

with right:
    with st.container(border=True, height="stretch"):
        st.subheader("Recent activities", icon=":material/history:", anchor=False)

        recent_employees = fetch_all("""
            SELECT
                first_name,
                last_name,
                job_title,
                joining_date
            FROM employees
            ORDER BY joining_date DESC
            LIMIT 4
        """)

        recent_leaves = fetch_all("""
            SELECT
                e.first_name,
                e.last_name,
                l.leave_type,
                l.status,
                l.applied_at
            FROM leaves l
            JOIN employees e
                ON l.employee_id = e.employee_id
            ORDER BY l.applied_at DESC
            LIMIT 4
        """)

        activities = []
        for first, last, title, joining_date in recent_employees:
            activities.append((
                str(joining_date or ""),
                "New hire",
                "violet",
                f"{first} {last} joined as {title or 'Team Member'}",
            ))

        status_colors = {
            "Approved": "green",
            "Pending": "orange",
            "Rejected": "red",
        }

        for first, last, leave_type, status, applied_at in recent_leaves:
            activities.append((
                str(applied_at or ""),
                status,
                status_colors.get(status, "blue"),
                f"{first} {last} submitted {leave_type} leave",
            ))

        activities.sort(key=lambda item: item[0], reverse=True)

        if activities:
            for activity_date, tag, color, description in activities[:6]:
                with st.container(border=True):
                    with st.container(
                        horizontal=True,
                        horizontal_alignment="distribute",
                        vertical_alignment="center",
                    ):
                        st.markdown(description)
                        st.badge(tag, color=color)
                    st.caption(activity_date)
        else:
            st.info("No recent activities available yet.", icon=":material/info:")

st.space("small")


# ==========================================
# TODAY'S WORKFORCE SUMMARY
# ==========================================

st.subheader("Today's workforce summary", icon=":material/today:", anchor=False)

with st.grid(4, gap="medium"):
    st.metric(
        ":blue[:material/badge:] Active employees",
        data["active"],
        border=True,
        height="stretch",
    )
    st.metric(
        ":green[:material/check_circle:] Present today",
        data["present"],
        border=True,
        height="stretch",
    )
    st.metric(
        ":orange[:material/schedule:] Late today",
        data["late"],
        border=True,
        height="stretch",
    )
    st.metric(
        ":red[:material/cancel:] Absent today",
        data["absent"],
        border=True,
        height="stretch",
    )

st.caption("WorkForce Pro · Employee & HR Management System · Live SQLite data")
