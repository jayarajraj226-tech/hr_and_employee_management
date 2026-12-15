from contextlib import closing
from datetime import date

import pandas as pd
import streamlit as st

from database import get_connection
from models.attendance import Attendance
from models.leave import Leave
from models.notification import Notification
from models.performance import Performance
from models.task import Task


def render_hr_dashboard(user):
    """Render the HR operational & analytics dashboard."""
    st.title("HR workspace", icon=":material/badge:", anchor=False)
    st.caption(
        f"Welcome, **{user.get('full_name', user['username'])}** · Real-time attendance, "
        f"8-hour compliance, leave approvals, tasks, and performance."
    )

    att = Attendance()
    today_iso = att._company_now().strftime("%Y-%m-%d")

    with closing(get_connection()) as conn:
        total_emp = conn.execute("SELECT COUNT(*) FROM employees WHERE employment_status = 'Active'").fetchone()[0] or 0
        on_leave_today = conn.execute(
            "SELECT COUNT(DISTINCT employee_id) FROM leaves WHERE status = 'Approved' AND ? BETWEEN start_date AND end_date",
            (today_iso,),
        ).fetchone()[0] or 0
        att_rows = conn.execute(
            """
            SELECT strftime('%Y-%m', attendance_date),
                   SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END),
                   SUM(CASE WHEN status = 'Late' THEN 1 ELSE 0 END),
                   SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END)
            FROM attendance
            GROUP BY strftime('%Y-%m', attendance_date)
            ORDER BY strftime('%Y-%m', attendance_date) DESC
            LIMIT 6
            """
        ).fetchall()

    _, present, late, absent, shortfall, incomplete = att.get_attendance_summary(today_iso)
    _, pending_lv, _, _ = Leave().get_leave_summary()
    t_total, t_assigned, t_prog, t_done, t_overdue = Task().get_task_summary()
    rev_cnt, avg_rating, _, _ = Performance().get_performance_summary()
    unread = Notification.get_unread_count(user["user_id"])

    with st.grid(4, gap="medium"):
        st.metric(":violet[:material/group:] Total active staff", total_emp, border=True, height="stretch")
        st.metric(":green[:material/check_circle:] Present today", present + late, border=True, height="stretch")
        st.metric(":red[:material/person_off:] Absent today", absent, border=True, height="stretch")
        st.metric(":blue[:material/beach_access:] On leave today", on_leave_today, border=True, height="stretch")

    st.space("small")
    with st.grid(4, gap="medium"):
        st.metric(":orange[:material/event_note:] Pending leaves", pending_lv, border=True, height="stretch")
        st.metric(":orange[:material/hourglass_bottom:] Shortfall (< 8h)", shortfall, border=True, height="stretch")
        st.metric(":blue[:material/pending:] Incomplete check-out", incomplete, border=True, height="stretch")
        st.metric(":red[:material/warning:] Overdue tasks", t_overdue, border=True, height="stretch")

    st.space("small")
    with st.grid(3, gap="medium"):
        st.metric("Pending / In-progress tasks", t_assigned + t_prog, border=True, height="stretch")
        st.metric("Avg performance rating", f"{avg_rating}/5" if rev_cnt else "Not Reviewed", border=True, height="stretch")
        st.metric("Unread HR alerts", unread, border=True, height="stretch")

    st.space("small")
    c1, c2 = st.columns([1.3, 1], gap="medium")
    with c1:
        with st.container(border=True, height="stretch"):
            st.subheader("Monthly attendance trends", icon=":material/bar_chart:", anchor=False)
            att_rows = list(reversed(att_rows))
            if att_rows:
                df = pd.DataFrame(att_rows, columns=["Month", "Present", "Late", "Absent"])
                df["Month"] = df["Month"].astype(str)
                st.echarts_chart(
                    {
                        "legend": {"top": 0},
                        "tooltip": {"trigger": "axis"},
                        "dataset": {"source": df},
                        "xAxis": {"type": "category"},
                        "yAxis": {"type": "value", "minInterval": 1},
                        "series": [
                            {"type": "bar", "name": "Present", "itemStyle": {"color": "#34D399"}, "encode": {"x": "Month", "y": "Present"}},
                            {"type": "bar", "name": "Late", "itemStyle": {"color": "#FB923C"}, "encode": {"x": "Month", "y": "Late"}},
                            {"type": "bar", "name": "Absent", "itemStyle": {"color": "#F87171"}, "encode": {"x": "Month", "y": "Absent"}},
                        ],
                    },
                    height=290,
                    alt="Monthly attendance trends across Present, Late, and Absent",
                )
            else:
                st.info("No attendance records available yet.", icon=":material/info:")

    with c2:
        with st.container(border=True, height="stretch"):
            st.subheader("HR quick actions", icon=":material/bolt:", anchor=False)
            st.page_link("app_pages/13_Employee_Activity_Reports.py", label="Employee Activity & Productivity Report", icon=":material/monitoring:")
            st.page_link("app_pages/4_Attendance_Management.py", label="Attendance & 8h Shortfall Reports", icon=":material/event_available:")
            st.page_link("app_pages/5_Leave_Management.py", label=f"Leave Approvals ({pending_lv} pending)", icon=":material/event_note:")
            st.page_link("app_pages/7_Performance_Management.py", label="Performance Evaluations", icon=":material/trending_up:")
            st.page_link("app_pages/11_Task_Management.py", label="Company Task Reports", icon=":material/assignment:")
            st.page_link("app_pages/14_Notifications.py", label=f"Notifications ({unread} unread)", icon=":material/notifications:")
