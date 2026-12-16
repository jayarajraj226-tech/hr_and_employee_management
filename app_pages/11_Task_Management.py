from datetime import date, timedelta

import pandas as pd
import streamlit as st

from models.employee import Employee
from models.task import Task
from utils.authentication import require_role
from utils.permissions import get_authorized_employee_ids
from utils.ui import trigger_heroic_fx


user = require_role(["Admin", "HR", "Manager", "Team Leader", "Employee"])
task_model = Task()

PRIORITY_COLORS = {
    "Low": "gray",
    "Medium": "blue",
    "High": "orange",
    "Critical": "red",
}

STATUS_COLORS = {
    "Assigned": "blue",
    "In Progress": "violet",
    "On Hold": "orange",
    "Completed": "green",
    "Overdue": "red",
}


def _render_employee_tasks(current_user):
    st.title("My tasks", icon=":material/task_alt:", anchor=False)
    st.caption("View tasks assigned by your Team Leader or Manager, update progress, and mark completion.")

    emp_id = current_user.get("employee_id")
    if not emp_id:
        st.error("Your account is not linked to an employee profile.", icon=":material/error:")
        st.stop()

    tasks = task_model.get_tasks_for_employee(emp_id)
    total, assigned, in_prog, completed, overdue = task_model.get_task_summary([emp_id])

    with st.grid(5, gap="small"):
        st.metric("Total tasks", total, border=True, height="stretch")
        st.metric(":blue[:material/assignment:] Pending", assigned, border=True, height="stretch")
        st.metric(":violet[:material/autorenew:] In progress", in_prog, border=True, height="stretch")
        st.metric(":green[:material/check_circle:] Completed", completed, border=True, height="stretch")
        st.metric(":red[:material/warning:] Overdue", overdue, border=True, height="stretch")

    st.space("small")
    f1, f2, f3 = st.columns(3)
    with f1:
        f_status = st.selectbox("Status", ["All"] + Task.STATUSES)
    with f2:
        f_prio = st.selectbox("Priority", ["All"] + Task.PRIORITIES)
    with f3:
        f_deadline = st.selectbox("Deadline", ["All", "Due within 3 days", "Overdue only"])

    today_iso = task_model._today_ist()
    soon_iso = (date.fromisoformat(today_iso) + timedelta(days=3)).isoformat()

    filtered = tasks
    if f_status != "All":
        filtered = [t for t in filtered if t[9] == f_status]
    if f_prio != "All":
        filtered = [t for t in filtered if t[8] == f_prio]
    if f_deadline == "Due within 3 days":
        filtered = [t for t in filtered if t[7] <= soon_iso and t[9] != "Completed"]
    elif f_deadline == "Overdue only":
        filtered = [t for t in filtered if t[9] == "Overdue"]

    if not filtered:
        st.info("No tasks match your filters.", icon=":material/info:")
        return

    for row in filtered:
        (
            tid,
            title,
            desc,
            instr,
            assigned_by_name,
            assigned_by_role,
            assigned_dt,
            deadline,
            priority,
            status,
            comp_dt,
            comp_notes,
        ) = row

        with st.container(border=True):
            with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
                st.markdown(f"**TASK{tid:04d} · {title}**")
                with st.container(horizontal=True, width="content", gap="small"):
                    st.badge(priority, color=PRIORITY_COLORS.get(priority, "blue"))
                    st.badge(status, color=STATUS_COLORS.get(status, "blue"))

            st.caption(
                f"Assigned by **{assigned_by_name}** ({assigned_by_role}) on {assigned_dt} · "
                f"Deadline: **{deadline}**"
                + (f" · Completed: **{comp_dt}**" if comp_dt else "")
            )
            if desc:
                st.write(desc)
            if instr:
                st.info(f"Instructions: {instr}", icon=":material/lightbulb:")
            if comp_notes:
                st.caption(f"Completion notes: {comp_notes}")

            with st.expander("Update progress & comments", icon=":material/edit_note:"):
                with st.form(f"emp_task_update_{tid}"):
                    new_status = st.selectbox(
                        "Status",
                        ["Assigned", "In Progress", "On Hold", "Completed"],
                        index=["Assigned", "In Progress", "On Hold", "Completed"].index(status)
                        if status in ["Assigned", "In Progress", "On Hold", "Completed"]
                        else 0,
                        key=f"st_{tid}",
                    )
                    comment = st.text_area(
                        "Progress comment / completion notes",
                        placeholder="Share your update or completion summary...",
                        key=f"cm_{tid}",
                    )
                    if st.form_submit_button("Save update", type="primary", width="stretch"):
                        task_model.update_task_status(
                            tid,
                            current_user["user_id"],
                            new_status,
                            comment=comment,
                            completion_notes=comment if new_status == "Completed" and comment.strip() else None,
                        )
                        trigger_heroic_fx(
                            f"TASK{tid:04d} updated to {new_status}!",
                            effect="balloons" if new_status == "Completed" else "toast",
                            icon=":material/task_alt:",
                        )
                        st.rerun()

                updates = task_model.get_task_updates(tid)
                if updates:
                    st.caption("Activity log")
                    for _, uname, urole, ucomment, old_s, new_s, ts in updates[:5]:
                        st.caption(f"• {ts} — **{uname}** ({urole}): {ucomment} [{old_s or 'New'} → {new_s}]")


if user["role"] == "Employee":
    _render_employee_tasks(user)
    st.stop()


# ==================================================
# TEAM LEADER / MANAGER / HR / ADMIN VIEW
# ==================================================

allowed_ids = get_authorized_employee_ids(user)
is_hr_admin = user["role"] in ("Admin", "HR")
can_assign = user["role"] in ("Admin", "Manager", "Team Leader")

st.title(
    "Task reports" if user["role"] == "HR" else "Task management",
    icon=":material/assignment:",
    anchor=False,
)
if is_hr_admin:
    st.caption("Company-wide task progress, overdue monitoring, and completion analytics.")
else:
    st.caption(f"Assign tasks, set deadlines & priorities, and monitor progress for your {user['role']} team.")

total, assigned, in_prog, completed, overdue = task_model.get_task_summary(allowed_ids)
with st.grid(5, gap="small"):
    st.metric("Total tasks", total, border=True, height="stretch")
    st.metric(":blue[:material/assignment:] Assigned", assigned, border=True, height="stretch")
    st.metric(":violet[:material/autorenew:] In progress", in_prog, border=True, height="stretch")
    st.metric(":green[:material/check_circle:] Completed", completed, border=True, height="stretch")
    st.metric(":red[:material/warning:] Overdue", overdue, border=True, height="stretch")

emp_model = Employee()
employees = emp_model.get_all_employees()
active_employees = [e for e in employees if e[11] == "Active"]
if allowed_ids is not None:
    active_employees = [e for e in active_employees if e[0] in allowed_ids]

if can_assign:
    with st.expander("Assign new task", icon=":material/add_task:", expanded=False):
        if not active_employees:
            st.warning("No active employees are assigned to your team/department yet.")
        else:
            emp_opts = {f"EMP{e[0]:04d} - {e[1]} {e[2]} ({e[7] or 'Staff'})": e[0] for e in active_employees}
            with st.form("assign_task_form", clear_on_submit=True):
                sel_emp = st.selectbox("Select employee", list(emp_opts.keys()))
                t_title = st.text_input("Task title", placeholder="e.g., Prepare Q4 sprint report")
                t_desc = st.text_area("Task description", placeholder="Detailed requirements...")
                c1, c2, c3 = st.columns(3)
                with c1:
                    t_prio = st.selectbox("Priority", Task.PRIORITIES, index=1)
                with c2:
                    t_assigned_dt = st.date_input("Assigned date", value=date.today())
                with c3:
                    t_deadline = st.date_input("Deadline", value=date.today() + timedelta(days=3), min_value=date.today())
                t_instr = st.text_input("Additional instructions (optional)")

                if st.form_submit_button("Assign task", icon=":material/send:", type="primary", width="stretch"):
                    try:
                        tid = task_model.create_task(
                            t_title,
                            t_desc,
                            user["user_id"],
                            user["role"],
                            emp_opts[sel_emp],
                            t_deadline.isoformat(),
                            priority=t_prio,
                            instructions=t_instr,
                            assigned_date=t_assigned_dt.isoformat(),
                        )
                        trigger_heroic_fx(
                            f"Task TASK{tid:04d} assigned!",
                            effect="balloons",
                            icon=":material/assignment_turned_in:",
                        )
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))

st.space("small")
view_mode = st.segmented_control(
    "View mode",
    ["Table", "Kanban board", "Edit / Reassign"],
    default="Table",
    required=True,
)

tasks = task_model.get_tasks_for_employees(allowed_ids)

if not tasks:
    st.info("No tasks found in this scope.", icon=":material/info:")
    st.stop()

if view_mode == "Table":
    df = pd.DataFrame(
        [
            {
                "Task ID": f"TASK{r[0]:04d}",
                "Title": r[1],
                "Assigned To": f"EMP{r[7]:04d} - {r[8]}",
                "Department": r[9],
                "Assigned By": f"{r[5]} ({r[6]})",
                "Priority": r[12],
                "Status": r[13],
                "Deadline": r[11],
                "Completed": r[14] or "-",
            }
            for r in tasks
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)
    st.download_button(
        "Export tasks CSV",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name="tasks_report.csv",
        mime="text/csv",
        icon=":material/download:",
    )

elif view_mode == "Kanban board":
    cols = st.columns(4, gap="small")
    lanes = [
        ("Assigned", "blue"),
        ("In Progress", "violet"),
        ("Completed", "green"),
        ("Overdue", "red"),
    ]
    for col, (lane_status, color) in zip(cols, lanes):
        with col:
            lane_tasks = [t for t in tasks if t[13] == lane_status]
            st.markdown(f"**:{color}[{lane_status}]** ({len(lane_tasks)})")
            for t in lane_tasks[:12]:
                with st.container(border=True):
                    st.markdown(f"**TASK{t[0]:04d} · {t[1]}**")
                    st.caption(f"{t[8]} · Due {t[11]}")
                    st.badge(t[12], color=PRIORITY_COLORS.get(t[12], "blue"))

elif view_mode == "Edit / Reassign":
    if not can_assign:
        st.info("HR has read-only visibility on task assignments.")
    else:
        t_opts = {f"TASK{r[0]:04d} - {r[1]} ({r[8]})": r for r in tasks}
        sel_t_label = st.selectbox("Select task", list(t_opts.keys()))
        cur = t_opts[sel_t_label]
        emp_opts = {f"EMP{e[0]:04d} - {e[1]} {e[2]}": e[0] for e in active_employees}
        emp_keys = list(emp_opts.keys())
        emp_vals = list(emp_opts.values())
        default_idx = emp_vals.index(cur[7]) if cur[7] in emp_vals else 0

        with st.form("edit_task_form"):
            new_title = st.text_input("Title", value=cur[1])
            new_desc = st.text_area("Description", value=cur[2] or "")
            new_emp = st.selectbox("Assigned to", emp_keys, index=default_idx)
            c1, c2 = st.columns(2)
            with c1:
                new_prio = st.selectbox("Priority", Task.PRIORITIES, index=Task.PRIORITIES.index(cur[12]))
            with c2:
                new_dl = st.date_input("Deadline", value=date.fromisoformat(cur[11]))
            new_instr = st.text_input("Instructions", value=cur[3] or "")
            if st.form_submit_button("Save task changes", type="primary", width="stretch"):
                task_model.edit_or_reassign_task(
                    cur[0],
                    user["user_id"],
                    new_title,
                    new_desc,
                    emp_opts[new_emp],
                    new_dl.isoformat(),
                    new_prio,
                    new_instr,
                )
                st.success("Task updated!")
                st.rerun()
