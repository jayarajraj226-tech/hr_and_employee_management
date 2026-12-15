import streamlit as st

from models.attendance import Attendance
from models.leave import Leave
from models.notification import Notification
from models.performance import Performance
from models.task import Task
from utils.permissions import get_authorized_employee_ids


def render_team_leader_dashboard(user):
    """Render the Team Leader workspace dashboard."""
    st.title("Team leader dashboard", icon=":material/supervisor_account:", anchor=False)
    st.caption(f"Welcome, **{user.get('full_name', user['username'])}** · Manage your team's daily tasks, attendance, and ratings.")

    team_ids = get_authorized_employee_ids(user)
    att = Attendance()
    task_model = Task()
    leave_model = Leave()
    perf_model = Performance()

    _, present, late, absent, shortfall, incomplete = att.get_attendance_summary(employee_ids=team_ids)
    t_total, t_assigned, t_prog, t_done, t_overdue = task_model.get_task_summary(team_ids)
    _, pending_lv, _, _ = leave_model.get_leave_summary(team_ids)
    _, avg_rating, _, _ = perf_model.get_performance_summary(team_ids)
    unread = Notification.get_unread_count(user["user_id"])

    with st.grid(4, gap="medium"):
        st.metric(":violet[:material/groups:] Team members", len(team_ids), border=True, height="stretch")
        st.metric(":green[:material/check_circle:] Present today", present + late, border=True, height="stretch")
        st.metric(":blue[:material/assignment:] Active tasks", t_assigned + t_prog, border=True, height="stretch")
        st.metric(":red[:material/warning:] Overdue tasks", t_overdue, border=True, height="stretch")

    st.space("small")
    with st.grid(4, gap="medium"):
        st.metric(":green[:material/task_alt:] Completed tasks", t_done, border=True, height="stretch")
        st.metric(":orange[:material/event_note:] Pending team leaves", pending_lv, border=True, height="stretch")
        st.metric(":blue[:material/star:] Avg team rating", f"{avg_rating}/5" if avg_rating else "—", border=True, height="stretch")
        st.metric(":orange[:material/notifications:] Unread alerts", unread, border=True, height="stretch")

    st.space("small")
    c1, c2 = st.columns([1.3, 1], gap="medium")
    with c1:
        with st.container(border=True, height="stretch"):
            st.subheader("Recent team tasks", icon=":material/list_alt:", anchor=False)
            tasks = task_model.get_tasks_for_employees(team_ids)
            if tasks:
                for t in tasks[:5]:
                    with st.container(border=True):
                        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
                            st.markdown(f"**TASK{t[0]:04d} · {t[1]}** ({t[8]})")
                            st.badge(t[13], color="green" if t[13] == "Completed" else ("red" if t[13] == "Overdue" else "blue"))
                        st.caption(f"Priority: {t[12]} · Deadline: {t[11]}")
            else:
                st.info("No tasks assigned to your team yet.", icon=":material/info:")

    with c2:
        with st.container(border=True, height="stretch"):
            st.subheader("Team leader workspace", icon=":material/bolt:", anchor=False)
            st.page_link("app_pages/11_Task_Management.py", label="Assign & Monitor Tasks", icon=":material/assignment:")
            st.page_link("app_pages/7_Performance_Management.py", label="Evaluate Employee Performance", icon=":material/trending_up:")
            st.page_link("app_pages/4_Attendance_Management.py", label="Team Attendance Overview", icon=":material/event_available:")
            st.page_link("app_pages/5_Leave_Management.py", label="Team Leave Status", icon=":material/event_note:")
            st.page_link("app_pages/14_Notifications.py", label=f"Notifications ({unread} unread)", icon=":material/notifications:")
