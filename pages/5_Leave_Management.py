
import streamlit as st
import pandas as pd
import sqlite3

from datetime import date

from models.leave import Leave
from utils.authentication import require_role, logout


# ==================================================
# 1. PAGE CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="Leave Management",
    page_icon="📅",
    layout="wide"
)

user = require_role(["Admin", "HR"])

leave = Leave()

st.title("📅 Leave Management")
st.caption("Manage employee leave applications and approvals.")


# ==================================================
# 2. LOAD EMPLOYEES
# ==================================================

employees = leave.get_employees()

employee_options = {
    f"EMP{row[0]:04d} - {row[1]} {row[2]}": row[0]
    for row in employees
}


# ==================================================
# 3. APPLY FOR LEAVE
# ==================================================

st.header("Apply Employee Leave")

if not employees:

    st.warning("No active employees found. Register employees first.")

else:

    with st.form("leave_application_form", clear_on_submit=True):

        selected_employee = st.selectbox(
            "Select Employee",
            list(employee_options.keys())
        )

        leave_type = st.selectbox(
            "Leave Type",
            Leave.LEAVE_TYPES
        )

        col1, col2 = st.columns(2)

        with col1:

            start_date = st.date_input(
                "Start Date",
                value=date.today(),
                min_value=date.today()
            )

        with col2:

            end_date = st.date_input(
                "End Date",
                value=date.today(),
                min_value=date.today()
            )

        total_days = (
            (end_date - start_date).days + 1
            if end_date >= start_date
            else 0
        )

        st.info(f"Total Leave Days: {total_days}")

        reason = st.text_area(
            "Reason for Leave",
            placeholder="Enter the reason for requesting leave..."
        )

        submitted = st.form_submit_button(
            "Submit Leave Application",
            use_container_width=True
        )

        if submitted:

            if start_date > end_date:

                st.error("End date cannot be before start date.")

            elif not reason.strip():

                st.error("Please enter a leave reason.")

            else:

                try:

                    leave_id = leave.apply_leave(
                        employee_options[selected_employee],
                        leave_type,
                        start_date.isoformat(),
                        end_date.isoformat(),
                        reason
                    )

                    st.success(
                        f"Leave application submitted successfully! "
                        f"Leave ID: LEAVE{leave_id:04d}"
                    )

                    st.rerun()

                except ValueError as error:

                    st.error(str(error))

                except sqlite3.Error as error:

                    st.error(f"Database error: {error}")


st.divider()


# ==================================================
# 4. LEAVE OVERVIEW
# ==================================================

st.header("Leave Overview")

summary = leave.get_leave_summary()

total_requests = summary[0]
pending_requests = summary[1]
approved_requests = summary[2]
rejected_requests = summary[3]

col1, col2, col3, col4 = st.columns(4)

col1.metric("Total Requests", total_requests)
col2.metric("Pending", pending_requests)
col3.metric("Approved", approved_requests)
col4.metric("Rejected", rejected_requests)


st.divider()


# ==================================================
# 5. APPROVE / REJECT LEAVE
# ==================================================

st.header("Leave Approval Management")

pending_leaves = leave.get_pending_leaves()

if pending_leaves:

    pending_options = {
        (
            f"LEAVE{row[0]:04d} - "
            f"{row[2]} {row[3]} "
            f"({row[4]})"
        ): row
        for row in pending_leaves
    }

    selected_request = st.selectbox(
        "Select Pending Leave Request",
        list(pending_options.keys())
    )

    selected = pending_options[selected_request]

    col1, col2 = st.columns(2)

    with col1:

        st.write(f"**Employee:** {selected[2]} {selected[3]}")
        st.write(f"**Leave Type:** {selected[4]}")
        st.write(f"**Start Date:** {selected[5]}")
        st.write(f"**End Date:** {selected[6]}")

    with col2:

        days = leave.calculate_leave_days(
            selected[5],
            selected[6]
        )

        st.write(f"**Total Days:** {days}")
        st.write(f"**Reason:** {selected[7]}")
        st.write(f"**Status:** {selected[8]}")

    col1, col2 = st.columns(2)

    with col1:

        if st.button(
            "Approve Leave",
            type="primary",
            use_container_width=True
        ):

            try:

                updated = leave.update_leave_status(
                    selected[0],
                    "Approved"
                )

                if updated:

                    st.success("Leave approved successfully!")
                    st.rerun()

                else:

                    st.warning("This request has already been processed.")

            except sqlite3.Error as error:

                st.error(f"Approval failed: {error}")

    with col2:

        if st.button(
            "Reject Leave",
            use_container_width=True
        ):

            try:

                updated = leave.update_leave_status(
                    selected[0],
                    "Rejected"
                )

                if updated:

                    st.warning("Leave request rejected.")
                    st.rerun()

                else:

                    st.warning("This request has already been processed.")

            except sqlite3.Error as error:

                st.error(f"Rejection failed: {error}")

else:

    st.info("There are no pending leave requests.")


st.divider()


# ==================================================
# 6. LEAVE HISTORY
# ==================================================

st.header("Employee Leave History")

all_leaves = leave.get_all_leaves()

if all_leaves:

    status_filter = st.selectbox(
        "Filter by Status",
        ["All", "Pending", "Approved", "Rejected"]
    )

    employee_filter = st.selectbox(
        "Filter by Employee",
        ["All Employees"] + list(employee_options.keys()),
        key="leave_employee_filter"
    )

    filtered_leaves = all_leaves

    if status_filter != "All":

        filtered_leaves = [
            row for row in filtered_leaves
            if row[8] == status_filter
        ]

    if employee_filter != "All Employees":

        selected_id = employee_options[employee_filter]

        filtered_leaves = [
            row for row in filtered_leaves
            if row[1] == selected_id
        ]

    if filtered_leaves:

        leave_data = []

        for row in filtered_leaves:

            days = leave.calculate_leave_days(
                row[5],
                row[6]
            )

            leave_data.append({
                "Leave ID": f"LEAVE{row[0]:04d}",
                "Employee ID": f"EMP{row[1]:04d}",
                "Employee Name": f"{row[2]} {row[3]}",
                "Leave Type": row[4],
                "Start Date": row[5],
                "End Date": row[6],
                "Total Days": days,
                "Reason": row[7],
                "Status": row[8],
                "Applied At": row[9]
            })

        df = pd.DataFrame(leave_data)

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )

        csv_data = df.to_csv(index=False).encode("utf-8")

        st.download_button(
            "Download Leave Report",
            data=csv_data,
            file_name="leave_report.csv",
            mime="text/csv"
        )

    else:

        st.info("No leave records match your filters.")

else:

    st.info("No leave applications found.")


# ==================================================
# 7. LOGOUT
# ==================================================

st.divider()

if st.button("Logout"):
    logout()
