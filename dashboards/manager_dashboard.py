import pandas as pd
import streamlit as st

from models.attendance import Attendance
from models.leave import Leave
from models.notification import Notification
from models.performance import Performance
from models.task import Task
from utils.permissions import get_authorized_employee_ids


def render_manager_dashboard(user):
    """Render the Manager workspace dashboard."""
    st.title("Manager dashboard", icon=":material/business_center:", anchor=False)
    st.caption(f"Welcome, **{user.get('full_name', user['username'])}** · Department & team productivity overview.")

    team_ids = get_authorized_employee_ids(user)
    att = Attendance()
    task_model = Task()
    leave_model = Leave()
    perf_model = Performance()

    _, present, late, absent, shortfall, incomplete = att.get_attendance_summary(employee_ids=team_ids)
    t_total, t_assigned, t_prog, t_done, t_overdue = task_model.get_task_summary(team_ids)
    _, pending_lv, approved_lv, _ = leave_model.get_leave_summary(team_ids)
    rev_cnt, avg_rating, _, _ = perf_model.get_performance_summary(team_ids)
    unread = Notification.get_unread_count(user["user_id"])

    with st.grid(4, gap="medium"):
        st.metric(":violet[:material/groups:] Authorized staff", len(team_ids), border=True, height="stretch")
        st.metric(":green[:material/check_circle:] Present today", present + late, border=True, height="stretch")
        st.metric(":blue[:material/assignment:] Open tasks", t_assigned + t_prog + t_overdue, border=True, height="stretch")
        st.metric(":red[:material/warning:] Overdue tasks", t_overdue, border=True, height="stretch")

    st.space("small")
    with st.grid(4, gap="medium"):
        st.metric(":green[:material/task_alt:] Completed tasks", t_done, border=True, height="stretch")
        st.metric(":orange[:material/event_note:] Pending team leaves", pending_lv, border=True, height="stretch")
        st.metric(":blue[:material/star:] Team avg rating", f"{avg_rating}/5" if rev_cnt else "—", border=True, height="stretch")
        st.metric(":orange[:material/notifications:] Unread alerts", unread, border=True, height="stretch")

    st.space("small")
    c1, c2 = st.columns([1.25, 1], gap="medium")
    with c1:
        with st.container(border=True, height="stretch"):
            st.subheader("Task status breakdown", icon=":material/bar_chart:", anchor=False)
            if t_total > 0:
                df = pd.DataFrame({
                    "Status": ["Assigned", "In Progress", "Completed", "Overdue"],
                    "Count": [t_assigned, t_prog, t_done, t_overdue],
                })
                st.echarts_chart(
                    {
                        "tooltip": {"trigger": "axis"},
                        "dataset": {"source": df},
                        "xAxis": {"type": "category"},
                        "yAxis": {"type": "value", "minInterval": 1},
                        "series": [{"type": "bar", "encode": {"x": "Status", "y": "Count"}}],
                    },
                    height=280,
                    alt="Manager team task distribution across statuses",
                )
            else:
                st.info("No tasks created in your department yet.", icon=":material/info:")

    with c2:
        with st.container(border=True, height="stretch"):
            st.subheader("Manager quick links", icon=":material/bolt:", anchor=False)
            st.page_link("app_pages/11_Task_Management.py", label="Task Assignment & Monitoring", icon=":material/assignment:")
            st.page_link("app_pages/7_Performance_Management.py", label="Performance Reviews", icon=":material/trending_up:")
            st.page_link("app_pages/4_Attendance_Management.py", label="Team Attendance Overview", icon=":material/event_available:")
            st.page_link("app_pages/5_Leave_Management.py", label="Team Leave Overview", icon=":material/event_note:")
            st.page_link("app_pages/14_Notifications.py", label=f"Notifications ({unread} unread)", icon=":material/notifications:")
