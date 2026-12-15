from contextlib import closing
from datetime import datetime

import streamlit as st

from database import get_connection
from models.attendance import Attendance
from models.leave import Leave
from models.notification import Notification
from models.task import Task


def render_employee_dashboard(user):
    """Render the personalized Employee workspace dashboard."""
    emp_id = user.get("employee_id")
    st.title("My workspace", icon=":material/dashboard:", anchor=False)

    if not emp_id:
        st.error("Your user account is not linked to an employee profile. Contact HR/Admin.", icon=":material/error:")
        st.stop()

    with closing(get_connection()) as conn:
        emp = conn.execute(
            """
            SELECT e.first_name || ' ' || e.last_name, COALESCE(d.department_name, 'Unassigned'),
                   COALESCE(e.job_title, 'Employee')
            FROM employees e
            LEFT JOIN departments d ON e.department_id = d.department_id
            WHERE e.employee_id = ?
            """,
            (emp_id,),
        ).fetchone()

    emp_name = emp[0] if emp else user.get("full_name", user["username"])
    dept_name = emp[1] if emp else "Unassigned"
    job_title = emp[2] if emp else "Employee"

    att = Attendance()
    now = att._company_now()
    req_hours, break_mins, _ = att._policy()
    today_rec = att.get_today_record(emp_id)

    st.caption(
        f"Welcome, **{emp_name}** (EMP{emp_id:04d}) · {job_title} · {dept_name} · "
        f"{now.strftime('%d %B %Y')}"
    )

    cin = today_rec[2] if today_rec else None
    cout = today_rec[3] if today_rec else None
    att_status = today_rec[4] if today_rec else "Not Checked In"
    total_hrs = today_rec[5] if today_rec else None

    elapsed = 0.0
    if cin and not cout:
        in_dt = datetime.strptime(f"{now.strftime('%Y-%m-%d')} {cin}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=now.tzinfo)
        elapsed = max(0.0, round((now - in_dt).total_seconds() / 3600.0 - (break_mins / 60.0), 2))
    elif total_hrs is not None:
        elapsed = float(total_hrs)
    remaining = max(0.0, round(req_hours - elapsed, 2))

    leave_model = Leave()
    annual_b, sick_b, casual_b = leave_model.get_leave_balances(emp_id)
    _, pending_lv, approved_lv, _ = leave_model.get_employee_leave_summary(emp_id)

    task_model = Task()
    t_total, t_assigned, t_prog, t_done, t_overdue = task_model.get_task_summary([emp_id])
    unread = Notification.get_unread_count(user["user_id"])

    with st.grid(4, gap="medium"):
        st.metric("Today's status", att_status, border=True, height="stretch")
        st.metric("Check-in / Check-out", f"{cin or '—'} / {cout or '—'}", border=True, height="stretch")
        st.metric("Worked / Remaining", f"{elapsed:.2f}h / {remaining:.2f}h", border=True, height="stretch")
        st.metric("Leave balance (A/S/C)", f"{annual_b:.0f} / {sick_b:.0f} / {casual_b:.0f}", border=True, height="stretch")

    st.space("small")
    with st.grid(4, gap="medium"):
        st.metric(":blue[:material/assignment:] Assigned tasks", t_assigned + t_prog, border=True, height="stretch")
        st.metric(":green[:material/check_circle:] Completed tasks", t_done, border=True, height="stretch")
        st.metric(":orange[:material/event_note:] Pending leaves", pending_lv, border=True, height="stretch")
        st.metric(":violet[:material/notifications:] Unread alerts", unread, border=True, height="stretch")

    st.space("small")
    col_tasks, col_actions = st.columns([1.35, 1], gap="medium")

    with col_tasks:
        with st.container(border=True, height="stretch"):
            st.subheader("Upcoming task deadlines", icon=":material/schedule:", anchor=False)
            my_tasks = [t for t in task_model.get_tasks_for_employee(emp_id) if t[9] != "Completed"]
            if my_tasks:
                for t in my_tasks[:5]:
                    with st.container(border=True):
                        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
                            st.markdown(f"**TASK{t[0]:04d} · {t[1]}**")
                            st.badge(t[9], color="red" if t[9] == "Overdue" else "blue")
                        st.caption(f"Priority: {t[8]} · Deadline: **{t[7]}** · Assigned by {t[4]}")
            else:
                st.success("No open tasks or upcoming deadlines.", icon=":material/check_circle:")

    with col_actions:
        with st.container(border=True, height="stretch"):
            st.subheader("Quick actions", icon=":material/bolt:", anchor=False)
            st.page_link("app_pages/4_Attendance_Management.py", label="Attendance Check-In / Out", icon=":material/event_available:")
            st.page_link("app_pages/5_Leave_Management.py", label="Apply for Leave & Check Status", icon=":material/event_note:")
            st.page_link("app_pages/11_Task_Management.py", label="Open My Tasks", icon=":material/task_alt:")
            st.page_link("app_pages/14_Notifications.py", label=f"Notifications ({unread} unread)", icon=":material/notifications:")
