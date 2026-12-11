
import streamlit as st
import pandas as pd
import sqlite3

from datetime import date, datetime

from models.attendance import Attendance
from utils.authentication import require_role, logout


# ==================================================
# 1. PAGE CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="Attendance Management",
    page_icon="📅",
    layout="wide"
)

user = require_role(["Admin", "HR"])

attendance = Attendance()

st.title("📅 Attendance Management")
st.caption("Manage employee attendance and working hours.")


# ==================================================
# 2. LOAD EMPLOYEES
# ==================================================

employees = attendance.get_employees()

if not employees:

    st.warning("No active employees found. Please register employees first.")

else:

    employee_options = {
        f"EMP{row[0]:04d} - {row[1]} {row[2]}": row[0]
        for row in employees
    }


    # ==================================================
    # 3. CHECK-IN / CHECK-OUT
    # ==================================================

    st.header("Employee Check-In / Check-Out")

    selected_employee = st.selectbox(
        "Select Employee",
        list(employee_options.keys()),
        key="attendance_employee"
    )

    selected_employee_id = employee_options[selected_employee]

    col1, col2 = st.columns(2)

    with col1:

        if st.button(
            "🟢 Check In",
            use_container_width=True
        ):

            try:

                status = attendance.check_in(
                    selected_employee_id
                )

                st.success(
                    f"Check-in successful! Status: {status}"
                )

                st.rerun()

            except sqlite3.IntegrityError:

                st.error(
                    "Attendance already exists for this employee today."
                )

            except sqlite3.Error as error:

                st.error(f"Check-in failed: {error}")

    with col2:

        if st.button(
            "🔴 Check Out",
            use_container_width=True
        ):

            try:

                result = attendance.check_out(
                    selected_employee_id
                )

                if result:

                    st.success("Check-out successful!")

                    st.rerun()

                else:

                    st.warning(
                        "No active check-in found for today. "
                        "Please check in first."
                    )

            except sqlite3.Error as error:

                st.error(f"Check-out failed: {error}")


    st.divider()


    # ==================================================
    # 4. MARK EMPLOYEE ABSENT
    # ==================================================

    st.header("Mark Employee Absent")

    col1, col2 = st.columns(2)

    with col1:

        absent_employee = st.selectbox(
            "Select Employee",
            list(employee_options.keys()),
            key="absent_employee"
        )

    with col2:

        absent_date = st.date_input(
            "Attendance Date",
            value=date.today(),
            max_value=date.today()
        )

    if st.button("Mark as Absent"):

        try:

            attendance.mark_absent(
                employee_options[absent_employee],
                absent_date.isoformat()
            )

            st.success("Employee marked as absent!")

            st.rerun()

        except sqlite3.IntegrityError:

            st.error(
                "Attendance already exists for this employee on this date."
            )

        except sqlite3.Error as error:

            st.error(f"Unable to mark absent: {error}")


    st.divider()


# ==================================================
# 5. ATTENDANCE OVERVIEW
# ==================================================

st.header("Attendance Overview")

summary_date = st.date_input(
    "Select Summary Date",
    value=date.today(),
    max_value=date.today(),
    key="summary_date"
)

summary = attendance.get_attendance_summary(
    summary_date.isoformat()
)

total = summary[0]
present = summary[1]
late = summary[2]
absent = summary[3]

col1, col2, col3, col4 = st.columns(4)

col1.metric("Total Records", total)
col2.metric("Present", present)
col3.metric("Late", late)
col4.metric("Absent", absent)

st.caption(
    "Total Records counts employees with an attendance record "
    "for the selected date, not the entire active workforce."
)


st.divider()


# ==================================================
# 6. ATTENDANCE RECORDS
# ==================================================

st.header("Attendance Records")

col1, col2 = st.columns(2)

with col1:

    start_date = st.date_input(
        "Start Date",
        value=date.today(),
        key="start_date"
    )

with col2:

    end_date = st.date_input(
        "End Date",
        value=date.today(),
        key="end_date"
    )

if start_date > end_date:

    st.error("Start date cannot be after end date.")

else:

    record_filter = st.selectbox(
        "Filter by Employee",
        ["All Employees"] + (
            list(employee_options.keys())
            if employees else []
        )
    )

    filter_employee_id = (
        employee_options[record_filter]
        if record_filter != "All Employees"
        else None
    )

    records = attendance.get_attendance_records(
        start_date.isoformat(),
        end_date.isoformat(),
        filter_employee_id
    )

    if records:

        attendance_data = []

        for row in records:

            check_in = row[6] or "-"
            check_out = row[7] or "-"

            working_hours = "-"

            if row[6] and row[7]:

                time_format = "%H:%M:%S"

                in_time = datetime.strptime(
                    row[6],
                    time_format
                )

                out_time = datetime.strptime(
                    row[7],
                    time_format
                )

                duration = out_time - in_time

                if duration.total_seconds() >= 0:

                    hours = duration.total_seconds() / 3600

                    working_hours = f"{hours:.2f} hrs"

            attendance_data.append({
                "Attendance ID": row[0],
                "Employee ID": f"EMP{row[1]:04d}",
                "Employee Name": f"{row[2]} {row[3]}",
                "Department": row[4] or "Unassigned",
                "Date": row[5],
                "Check In": check_in,
                "Check Out": check_out,
                "Working Hours": working_hours,
                "Status": row[8]
            })

        df = pd.DataFrame(attendance_data)

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )

        csv_data = df.to_csv(index=False).encode("utf-8")

        st.download_button(
            "Download Attendance Report",
            data=csv_data,
            file_name="attendance_report.csv",
            mime="text/csv"
        )

    else:

        st.info("No attendance records found for the selected filters.")


# ==================================================
# 7. LOGOUT
# ==================================================

st.divider()

if st.button("Logout"):
    logout()
