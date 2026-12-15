
import streamlit as st
import pandas as pd
import sqlite3

from datetime import date

from models.audit import AuditLog
from models.department import Department
from models.employee import Employee
from models.team import Team
from utils.authentication import create_user, require_role


def _resolve_department_id(selected_name, manual_name, dept_options):
    """Return existing department_id or create a new department if manually entered."""
    clean_manual = (manual_name or "").strip()
    if not clean_manual:
        return dept_options[selected_name]

    for existing_name, existing_id in dept_options.items():
        if existing_id is not None and existing_name.lower() == clean_manual.lower():
            return existing_id

    dept_model = Department()
    return dept_model.add_department(clean_manual, "")


# ==================================================
# 1. PAGE CONFIGURATION
# ==================================================


user = require_role(["Admin", "HR"])

employee = Employee()

st.title("Employee management", icon=":material/group:", anchor=False)
st.caption("Register Employees, Team Leaders, Managers, and HR staff with optional login accounts.")

if "emp_flash" in st.session_state:
    st.success(st.session_state.pop("emp_flash"), icon=":material/check_circle:")

team_model = Team()
teams = team_model.get_all_teams()
team_options = {"No Team": None}
for t in teams:
    team_options[f"TEAM{t[0]:03d} - {t[1]}"] = t[0]


# ==================================================
# 2. DEPARTMENT DATA
# ==================================================

departments = employee.get_departments()

department_options = {
    "No Department": None
}

for department_id, department_name in departments:
    department_options[department_name] = department_id


# ==================================================
# 3. ADD EMPLOYEE
# ==================================================

st.header("Add New Employee")

with st.form("add_employee_form", clear_on_submit=True):

    col1, col2 = st.columns(2)

    with col1:
        first_name = st.text_input("First Name")
        email = st.text_input("Email Address")

        gender = st.selectbox(
            "Gender",
            ["Male", "Female", "Other", "Prefer not to say"]
        )

        date_of_birth = st.date_input(
            "Date of Birth",
            value=date(2000, 1, 1),
            max_value=date.today()
        )

        job_title = st.text_input("Job Title")

    with col2:
        last_name = st.text_input("Last Name")
        phone = st.text_input("Phone Number")

        joining_date = st.date_input(
            "Joining Date",
            value=date.today()
        )

        department_name = st.selectbox(
            "Department",
            list(department_options.keys())
        )
        manual_department = st.text_input(
            "Or Enter Department Manually",
            placeholder="e.g., Engineering, Finance, HR"
        )

        salary = st.number_input(
            "Monthly Salary",
            min_value=0.0,
            value=15000.0,
            step=1000.0
        )

    st.divider()
    st.caption("Workspace Role & Login Account (creates login for Employee, Team Leader, Manager, or HR)")
    r_col1, r_col2, r_col3, r_col4 = st.columns(4)
    with r_col1:
        staff_role = st.selectbox(
            "Workspace Role",
            ["Employee", "Team Leader", "Manager", "HR"],
        )
    with r_col2:
        team_name_sel = st.selectbox(
            "Assign Team",
            list(team_options.keys()),
        )
    with r_col3:
        login_username = st.text_input(
            "Login Username (optional)",
            placeholder="e.g., tl_arun",
        )
    with r_col4:
        login_password = st.text_input(
            "Login Password (optional)",
            type="password",
            placeholder="Min 8 characters",
        )

    submitted = st.form_submit_button(
        "Register Employee",
        type="primary",
        width="stretch"
    )

    if submitted:

        if not first_name.strip() or not last_name.strip():
            st.error("First name and last name are required.")

        elif not email.strip() or "@" not in email.strip():
            st.error("Please enter a valid email address.")

        elif salary <= 0:
            st.error("Salary must be greater than zero.")

        elif joining_date < date_of_birth:
            st.error("Joining date cannot be before date of birth.")

        elif (login_username.strip() and not login_password) or (login_password and not login_username.strip()):
            st.error("Provide both Login Username and Login Password to create a login account.")

        elif login_password and len(login_password) < 8:
            st.error("Login Password must contain at least 8 characters.")

        else:

            try:
                dept_id = _resolve_department_id(department_name, manual_department, department_options)
                team_id = team_options[team_name_sel]
                employee_id = employee.add_employee(
                    first_name.strip(),
                    last_name.strip(),
                    email.strip().lower(),
                    phone.strip(),
                    gender,
                    date_of_birth.isoformat(),
                    joining_date.isoformat(),
                    job_title.strip(),
                    dept_id,
                    salary
                )

                if team_id is not None:
                    team_model.assign_employee(employee_id, team_id)

                msg = f"Registered {staff_role}: {first_name.strip()} {last_name.strip()} (EMP{employee_id:04d})."

                if login_username.strip() and login_password:
                    create_user(
                        login_username.strip(),
                        login_password,
                        staff_role,
                        employee_id=employee_id,
                        full_name=f"{first_name.strip()} {last_name.strip()}",
                        department_id=dept_id,
                        team_id=team_id,
                    )
                    msg += f" Login created: '{login_username.strip()}'."

                AuditLog.log(user["user_id"], "ADD_EMPLOYEE", "employee", employee_id, msg)
                st.cache_data.clear()
                st.session_state["emp_flash"] = msg
                st.rerun()

            except sqlite3.IntegrityError:
                st.error("Email address already registered.")

            except ValueError as error:
                st.error(str(error))

            except sqlite3.Error as error:
                st.error(f"Database error: {error}")


st.divider()


# ==================================================
# 4. EMPLOYEE STATISTICS
# ==================================================

st.header("Employee Overview")

employees = employee.get_all_employees()

total_employees = len(employees)

active_employees = sum(
    1 for row in employees
    if row[11] == "Active"
)

inactive_employees = total_employees - active_employees

col1, col2, col3 = st.columns(3)

col1.metric("Total Employees", total_employees, border=True)
col2.metric("Active Employees", active_employees, border=True)
col3.metric("Inactive Employees", inactive_employees, border=True)


st.divider()


# ==================================================
# 5. SEARCH AND DISPLAY EMPLOYEES
# ==================================================

st.header("Employee Records")

search = st.text_input(
    "Search Employee",
    placeholder="Search by name or email..."
)

if search.strip():

    displayed_employees = employee.search_employees(
        search.strip()
    )

    employee_data = displayed_employees

else:

    displayed_employees = employees

    employee_data = [
        (
            row[0],
            row[1],
            row[2],
            row[3],
            row[4],
            row[8],
            row[9],
            row[10],
            row[11]
        )
        for row in displayed_employees
    ]


if employee_data:

    columns = [
        "Employee ID",
        "First Name",
        "Last Name",
        "Email",
        "Phone",
        "Job Title",
        "Department",
        "Monthly Salary",
        "Status"
    ]

    df = pd.DataFrame(
        employee_data,
        columns=columns
    )

    df["Employee ID"] = df["Employee ID"].apply(
        lambda value: f"EMP{value:04d}"
    )

    st.dataframe(
        df,
        width="stretch",
        hide_index=True,
        column_config={
            "Monthly Salary": st.column_config.NumberColumn(
                "Monthly Salary",
                format="₹%.2f"
            )
        }
    )

else:

    st.info("No employee records found.")


st.divider()


# ==================================================
# 6. UPDATE EMPLOYEE
# ==================================================

st.header("Update Employee Details")

if employees:

    employee_options = {
        f"EMP{row[0]:04d} - {row[1]} {row[2]}": row
        for row in employees
    }

    selected_employee = st.selectbox(
        "Select Employee",
        list(employee_options.keys()),
        key="update_employee"
    )

    selected = employee_options[selected_employee]

    gender_options = [
        "Male",
        "Female",
        "Other",
        "Prefer not to say"
    ]

    current_gender = selected[5] or "Prefer not to say"

    if current_gender not in gender_options:
        gender_options.append(current_gender)

    current_department = next(
        (
            name
            for name, dep_id in department_options.items()
            if dep_id == selected[12]
        ),
        "No Department"
    )

    with st.form("update_employee_form"):

        col1, col2 = st.columns(2)

        with col1:

            new_first_name = st.text_input(
                "First Name",
                value=selected[1]
            )

            new_email = st.text_input(
                "Email Address",
                value=selected[3]
            )

            new_gender = st.selectbox(
                "Gender",
                gender_options,
                index=gender_options.index(current_gender)
            )

            new_dob = st.date_input(
                "Date of Birth",
                value=(
                    date.fromisoformat(selected[6])
                    if selected[6]
                    else date(2000, 1, 1)
                ),
                max_value=date.today()
            )

            new_job_title = st.text_input(
                "Job Title",
                value=selected[8] or ""
            )

        with col2:

            new_last_name = st.text_input(
                "Last Name",
                value=selected[2]
            )

            new_phone = st.text_input(
                "Phone Number",
                value=selected[4] or ""
            )

            new_joining_date = st.date_input(
                "Joining Date",
                value=date.fromisoformat(selected[7])
            )

            department_names = list(department_options.keys())

            new_department = st.selectbox(
                "Department",
                department_names,
                index=department_names.index(current_department)
            )
            new_manual_department = st.text_input(
                "Or Enter Department Manually",
                placeholder="Type a department name to assign/create",
                key="upd_manual_dept",
            )

            new_salary = st.number_input(
                "Monthly Salary",
                min_value=0.0,
                value=float(selected[10]),
                step=1000.0
            )

            new_status = st.selectbox(
                "Employment Status",
                ["Active", "Inactive"],
                index=(
                    0 if selected[11] == "Active" else 1
                )
            )

        update_button = st.form_submit_button(
            "Update Employee",
            width="stretch"
        )

        if update_button:

            if not new_first_name.strip() or not new_last_name.strip():
                st.error("Employee name is required.")

            elif not new_email.strip() or "@" not in new_email.strip():
                st.error("Please enter a valid email address.")

            elif new_salary <= 0:
                st.error("Salary must be greater than zero.")

            elif new_joining_date < new_dob:
                st.error("Invalid joining date.")

            else:

                try:

                    resolved_dept_id = _resolve_department_id(
                        new_department, new_manual_department, department_options
                    )
                    updated = employee.update_employee(
                        selected[0],
                        new_first_name.strip(),
                        new_last_name.strip(),
                        new_email.strip().lower(),
                        new_phone.strip(),
                        new_gender,
                        new_dob.isoformat(),
                        new_joining_date.isoformat(),
                        new_job_title.strip(),
                        resolved_dept_id,
                        new_salary,
                        new_status
                    )

                    if updated:
                        st.cache_data.clear()
                        st.session_state["emp_flash"] = "Employee updated successfully!"
                        st.rerun()

                    else:

                        st.warning(
                            "No employee record was updated."
                        )

                except sqlite3.IntegrityError:

                    st.error(
                        "Email address already exists."
                    )

                except sqlite3.Error as error:

                    st.error(
                        f"Update failed: {error}"
                    )

else:

    st.info("Register an employee before updating.")


st.divider()


# ==================================================
# 7. DELETE EMPLOYEE
# ==================================================

st.header("Delete Employee")

if employees:

    delete_options = {
        f"EMP{row[0]:04d} - {row[1]} {row[2]}": row[0]
        for row in employees
    }

    delete_selection = st.selectbox(
        "Select Employee to Delete",
        list(delete_options.keys()),
        key="delete_employee"
    )

    confirm_delete = st.checkbox(
        "I confirm that I want to permanently delete this employee."
    )

    if st.button(
        "Delete Employee",
        type="primary"
    ):

        if not confirm_delete:

            st.warning(
                "Please confirm before deleting."
            )

        else:

            try:

                deleted = employee.delete_employee(
                    delete_options[delete_selection]
                )

                if deleted:

                    st.success(
                        "Employee deleted successfully!"
                    )

                    st.rerun()

                else:

                    st.warning(
                        "Employee record not found."
                    )

            except sqlite3.IntegrityError:

                st.error(
                    "Cannot delete this employee because related "
                    "records exist. Change employment status to "
                    "Inactive instead."
                )

            except sqlite3.Error as error:

                st.error(
                    f"Delete failed: {error}"
                )

else:

    st.info("No employees available for deletion.")


# ==================================================
# 8. LOGOUT
# ==================================================

