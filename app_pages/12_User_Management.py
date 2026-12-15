import pandas as pd
import streamlit as st

from models.audit import AuditLog
from models.department import Department
from models.employee import Employee
from models.settings import SystemSettings
from models.team import Team
from utils.demo_seed import seed_demo_workspace
from utils.authentication import (
    ALLOWED_ROLES,
    create_user,
    delete_user_account,
    get_all_users,
    get_primary_admin_id,
    require_role,
    reset_user_password,
    update_user_account,
)


user = require_role(["Admin"])
primary_admin_id = get_primary_admin_id()
is_primary_admin = user["user_id"] == primary_admin_id

st.title("User management & settings", icon=":material/admin_panel_settings:", anchor=False)
st.caption("Manage company user accounts, role assignments, and system-wide HR policies.")

tab_users, tab_create, tab_settings = st.tabs(["User directory & edit", "Create user account", "System settings"])

departments = Department().get_all_departments()
dept_map = {"None": None}
for d in departments:
    dept_map[d[1]] = d[0]

teams = Team().get_all_teams()
team_map = {"None": None}
for t in teams:
    team_map[f"TEAM{t[0]:03d} - {t[1]}"] = t[0]

employees = Employee().get_all_employees()
emp_map = {"None": None}
for e in employees:
    emp_map[f"EMP{e[0]:04d} - {e[1]} {e[2]}"] = e[0]

with tab_users:
    users = get_all_users()
    if users:
        df = pd.DataFrame(
            [
                {
                    "User ID": f"USR{r[0]:03d}",
                    "Username": r[1],
                    "Full Name": r[2] or "-",
                    "Role": r[3],
                    "Status": "Active" if r[4] else "Inactive",
                    "Employee ID": f"EMP{r[5]:04d}" if r[5] else "-",
                    "Company Gmail": r[8] or "-",
                    "Created": r[9],
                }
                for r in users
            ]
        )
        st.dataframe(df, width="stretch", hide_index=True)

        st.subheader("Edit user / reset password", anchor=False)
        user_opts = {f"USR{r[0]:03d} - {r[1]} ({r[3]})": r for r in users}
        sel_u_label = st.selectbox("Select user", list(user_opts.keys()))
        cur = user_opts[sel_u_label]

        col_edit, col_pw = st.columns(2, gap="medium")
        with col_edit:
            with st.form("edit_user_form"):
                new_full = st.text_input("Full name", value=cur[2] or "")
                new_role = st.selectbox("Role", list(ALLOWED_ROLES), index=list(ALLOWED_ROLES).index(cur[3]) if cur[3] in ALLOWED_ROLES else 0)
                new_active = st.checkbox("Account active", value=bool(cur[4]))

                emp_vals = list(emp_map.values())
                new_emp = st.selectbox("Linked employee", list(emp_map.keys()), index=emp_vals.index(cur[5]) if cur[5] in emp_vals else 0)

                dept_vals = list(dept_map.values())
                new_dept = st.selectbox("Assigned department", list(dept_map.keys()), index=dept_vals.index(cur[6]) if cur[6] in dept_vals else 0)

                team_vals = list(team_map.values())
                new_team = st.selectbox("Assigned team", list(team_map.keys()), index=team_vals.index(cur[7]) if cur[7] in team_vals else 0)

                new_gmail = st.text_input("Company Gmail ID (Admin/HR)", value=cur[8] or "")

                if st.form_submit_button("Save user changes", type="primary", width="stretch"):
                    if cur[0] == user["user_id"] and not new_active:
                        st.error("You cannot deactivate your own Admin account.")
                    elif new_role == "Admin" and cur[3] != "Admin" and not is_primary_admin:
                        st.error("Only the Primary Admin can promote a user to Admin.")
                    elif cur[0] == primary_admin_id and (new_role != "Admin" or not new_active):
                        st.error("The Primary Admin cannot be demoted or deactivated.")
                    else:
                        try:
                            update_user_account(
                                cur[0],
                                new_role,
                                new_active,
                                full_name=new_full.strip() or None,
                                employee_id=emp_map[new_emp],
                                department_id=dept_map[new_dept],
                                team_id=team_map[new_team],
                                company_gmail=new_gmail,
                            )
                            AuditLog.log(user["user_id"], "UPDATE_USER", "user", cur[0], f"Role={new_role}, Active={new_active}")
                            st.success("User account updated!")
                            st.rerun()
                        except ValueError as err:
                            st.error(str(err))

        with col_pw:
            with st.form("reset_pw_form", clear_on_submit=True):
                st.markdown("**Reset user password**")
                pw1 = st.text_input("New password", type="password", placeholder="Min 8 characters")
                pw2 = st.text_input("Confirm password", type="password")
                if st.form_submit_button("Reset password", width="stretch"):
                    if pw1 != pw2:
                        st.error("Passwords do not match.")
                    else:
                        try:
                            reset_user_password(cur[0], pw1)
                            AuditLog.log(user["user_id"], "RESET_PASSWORD", "user", cur[0], f"Reset password for {cur[1]}")
                            st.success("Password updated!")
                        except ValueError as err:
                            st.error(str(err))

            if is_primary_admin and cur[0] != primary_admin_id:
                st.space("small")
                with st.container(border=True):
                    st.markdown("**Remove fired / inactive user**")
                    st.caption(f"Permanently delete **{cur[1]}** ({cur[3]}).")
                    if st.button(f"Delete user {cur[1]}", icon=":material/delete:", width="stretch"):
                        try:
                            delete_user_account(cur[0], user["user_id"])
                            AuditLog.log(user["user_id"], "DELETE_USER", "user", cur[0], f"Deleted {cur[1]} ({cur[3]})")
                            st.warning(f"User '{cur[1]}' deleted.")
                            st.rerun()
                        except ValueError as err:
                            st.error(str(err))

with tab_create:
    creatable_roles = list(ALLOWED_ROLES) if is_primary_admin else [r for r in ALLOWED_ROLES if r != "Admin"]
    with st.form("create_user_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            u_name = st.text_input("Username", placeholder="e.g., hr_priya")
            u_full = st.text_input("Full name", placeholder="e.g., Priya Nair")
            u_role = st.selectbox("Role", creatable_roles, index=creatable_roles.index("HR") if "HR" in creatable_roles else 0)
            u_gmail = st.text_input("Company Gmail ID (optional)", placeholder="hr@company.com")
        with c2:
            u_pw = st.text_input("Password", type="password", placeholder="Min 8 characters")
            u_emp = st.selectbox("Linked employee (for Employee role)", list(emp_map.keys()))
            u_dept = st.selectbox("Assigned department (for Manager)", list(dept_map.keys()))
            u_team = st.selectbox("Assigned team (for Team Leader)", list(team_map.keys()))

        if st.form_submit_button("Create user account", icon=":material/person_add:", type="primary", width="stretch"):
            try:
                uid = create_user(
                    u_name,
                    u_pw,
                    u_role,
                    employee_id=emp_map[u_emp],
                    company_gmail=u_gmail,
                    full_name=u_full,
                    department_id=dept_map[u_dept],
                    team_id=team_map[u_team],
                )
                AuditLog.log(user["user_id"], "CREATE_USER", "user", uid, f"Created {u_role} user '{u_name}'")
                st.success(f"User '{u_name}' ({u_role}) created!")
                st.rerun()
            except ValueError as err:
                st.error(str(err))

with tab_settings:
    cfg = SystemSettings.get_all_settings()
    with st.form("system_settings_form"):
        c1, c2 = st.columns(2)
        with c1:
            tz = st.text_input("Company timezone", value=cfg.get("company_timezone", "Asia/Kolkata"))
            req_hrs = st.number_input("Mandatory daily working hours", min_value=1.0, max_value=16.0, value=float(cfg.get("required_daily_hours", 8.0)), step=0.5)
            brk_mins = st.number_input("Default break time (minutes)", min_value=0, max_value=180, value=int(float(cfg.get("break_minutes", 0))), step=5)
        with c2:
            late_time = st.text_input("Late cutoff time (HH:MM)", value=cfg.get("late_cutoff_time", "09:15"))
            leave_policy = st.selectbox(
                "Leave approval workflow",
                ["HR_ONLY", "MANAGER_OR_HR"],
                index=0 if cfg.get("leave_approval_policy", "HR_ONLY") == "HR_ONLY" else 1,
            )
            custom_leaves = st.text_input(
                "Custom leave types (comma-separated)",
                value=cfg.get("custom_leave_types", ""),
                placeholder="e.g., Bereavement Leave, Study Leave",
            )

        if st.form_submit_button("Save system settings", icon=":material/save:", type="primary", width="stretch"):
            SystemSettings.set_setting("company_timezone", tz.strip() or "Asia/Kolkata")
            SystemSettings.set_setting("required_daily_hours", req_hrs)
            SystemSettings.set_setting("break_minutes", brk_mins)
            SystemSettings.set_setting("late_cutoff_time", late_time.strip() or "09:15")
            SystemSettings.set_setting("leave_approval_policy", leave_policy)
            SystemSettings.set_setting("custom_leave_types", custom_leaves.strip())
            AuditLog.log(user["user_id"], "UPDATE_SETTINGS", "system_settings", "global", "Updated workspace policies")
            st.success("System settings saved!")
            st.rerun()

    if is_primary_admin:
        st.space("small")
        with st.container(border=True):
            st.markdown("**Demo Workspace Data**")
            st.caption("Populate sample Manager (`mgr_rajesh`), Team Leader (`tl_meera`), Employees (`asha_emp`, `vikram_emp`), Attendance, Leaves, Tasks, and Reviews.")
            if st.button("Load sample demo data", icon=":material/dataset:", type="secondary"):
                seed_demo_workspace(actor_user_id=user["user_id"])
                st.cache_data.clear()
                st.success("Sample demo data loaded!")
                st.rerun()
