import pandas as pd
import streamlit as st

from models.audit import AuditLog
from models.department import Department
from models.employee import Employee
from models.team import Team
from utils.authentication import get_users_by_role, require_role


user = require_role(["Admin", "HR"])
team_model = Team()
dept_model = Department()
emp_model = Employee()

st.title("Team management", icon=":material/groups:", anchor=False)
st.caption("Organize departments into teams, assign Managers and Team Leaders, and link employees.")

departments = dept_model.get_all_departments()
dept_map = {"None": None}
for d in departments:
    dept_map[d[1]] = d[0]

managers = get_users_by_role("Manager")
mgr_map = {"Unassigned": None}
for uid, uname, fname in managers:
    mgr_map[f"{fname} (@{uname})"] = uid

team_leaders = get_users_by_role("Team Leader")
tl_map = {"Unassigned": None}
for uid, uname, fname in team_leaders:
    tl_map[f"{fname} (@{uname})"] = uid

with st.expander("Create new team", icon=":material/group_add:", expanded=False):
    with st.form("create_team_form", clear_on_submit=True):
        t_name = st.text_input("Team name", placeholder="e.g., Platform Engineering")
        c1, c2, c3 = st.columns(3)
        with c1:
            sel_dept = st.selectbox("Department", list(dept_map.keys()))
        with c2:
            sel_mgr = st.selectbox("Manager", list(mgr_map.keys()))
        with c3:
            sel_tl = st.selectbox("Team Leader", list(tl_map.keys()))
        t_desc = st.text_area("Description", placeholder="Team responsibilities...")

        if st.form_submit_button("Create team", icon=":material/add:", type="primary", width="stretch"):
            try:
                tid = team_model.create_team(
                    t_name,
                    department_id=dept_map[sel_dept],
                    manager_id=mgr_map[sel_mgr],
                    team_leader_id=tl_map[sel_tl],
                    description=t_desc,
                )
                AuditLog.log(user["user_id"], "CREATE_TEAM", "team", tid, f"Created team '{t_name}'")
                st.success(f"Team '{t_name}' created!")
                st.rerun()
            except ValueError as err:
                st.error(str(err))

st.subheader("Teams directory", icon=":material/workspaces:", anchor=False)
teams = team_model.get_all_teams()
if teams:
    df = pd.DataFrame(
        [
            {
                "Team ID": f"TEAM{r[0]:03d}",
                "Team Name": r[1],
                "Department": r[3],
                "Manager": r[5],
                "Team Leader": r[7],
                "Members": r[9],
                "Description": r[8] or "-",
            }
            for r in teams
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)

    st.space("small")
    col_assign, col_edit = st.columns(2, gap="medium")

    with col_assign:
        with st.container(border=True):
            st.subheader("Assign employee to team", icon=":material/person_add:", anchor=False)
            employees = emp_model.get_all_employees()
            if employees:
                emp_opts = {f"EMP{e[0]:04d} - {e[1]} {e[2]} ({e[8] or 'No Dept'})": e[0] for e in employees}
                team_opts = {"Unassign from team": None}
                for t in teams:
                    team_opts[f"TEAM{t[0]:03d} - {t[1]}"] = t[0]

                with st.form("assign_emp_team_form"):
                    sel_e = st.selectbox("Employee", list(emp_opts.keys()))
                    sel_t = st.selectbox("Target team", list(team_opts.keys()))
                    if st.form_submit_button("Update assignment", type="primary", width="stretch"):
                        team_model.assign_employee(emp_opts[sel_e], team_opts[sel_t])
                        AuditLog.log(
                            user["user_id"],
                            "ASSIGN_TEAM",
                            "employee",
                            emp_opts[sel_e],
                            f"Assigned to team {team_opts[sel_t]}",
                        )
                        st.success("Employee team assignment updated!")
                        st.rerun()
            else:
                st.info("No employees found.")

    with col_edit:
        with st.container(border=True):
            st.subheader("Update team leadership", icon=":material/manage_accounts:", anchor=False)
            t_edit_opts = {f"TEAM{t[0]:03d} - {t[1]}": t for t in teams}
            sel_edit_label = st.selectbox("Select team to edit", list(t_edit_opts.keys()))
            cur = t_edit_opts[sel_edit_label]

            with st.form("edit_team_form"):
                new_t_name = st.text_input("Team name", value=cur[1])
                new_dept = st.selectbox(
                    "Department",
                    list(dept_map.keys()),
                    index=list(dept_map.values()).index(cur[2]) if cur[2] in dept_map.values() else 0,
                )
                new_mgr = st.selectbox(
                    "Manager",
                    list(mgr_map.keys()),
                    index=list(mgr_map.values()).index(cur[4]) if cur[4] in mgr_map.values() else 0,
                )
                new_tl = st.selectbox(
                    "Team Leader",
                    list(tl_map.keys()),
                    index=list(tl_map.values()).index(cur[6]) if cur[6] in tl_map.values() else 0,
                )
                new_desc = st.text_area("Description", value=cur[8] or "")
                if st.form_submit_button("Save team changes", type="primary", width="stretch"):
                    try:
                        team_model.update_team(
                            cur[0],
                            new_t_name,
                            department_id=dept_map[new_dept],
                            manager_id=mgr_map[new_mgr],
                            team_leader_id=tl_map[new_tl],
                            description=new_desc,
                        )
                        AuditLog.log(user["user_id"], "UPDATE_TEAM", "team", cur[0], f"Updated team '{new_t_name}'")
                        st.success("Team updated!")
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))
else:
    st.info("No teams created yet. Use 'Create new team' above to get started.", icon=":material/info:")
