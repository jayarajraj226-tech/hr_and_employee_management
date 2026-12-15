
import streamlit as st
import pandas as pd
import sqlite3

from datetime import date

from models.leave import Leave
from utils.authentication import require_role
from utils.gmail_service import (
    build_auth_url,
    disconnect_gmail,
    get_active_hr_gmail,
    get_connected_gmail,
    is_oauth_configured,
    send_leave_decision_email,
    sync_leave_requests_from_gmail,
)


# ==================================================
# 1. PAGE CONFIGURATION
# ==================================================


user = require_role(["Admin", "HR", "Employee"])

leave = Leave()

st.title("Leave management", icon=":material/event_note:", anchor=False)


def _render_employee_leave_view(current_user):
    """Render self-service leave request and approval status view for an Employee."""
    employee_id = current_user.get("employee_id")
    if not employee_id:
        st.error(
            "Your user account is not linked to an employee profile. Please contact HR/Admin.",
            icon=":material/error:",
        )
        st.stop()

    st.caption("Submit leave requests and track whether HR/Admin has approved or rejected them.")

    hr_gmail = get_active_hr_gmail()
    if hr_gmail:
        st.info(
            f"You can also email leave requests to **{hr_gmail}** from your registered work email.",
            icon=":material/mail:",
        )

    st.subheader("Request leave", icon=":material/add_circle:", anchor=False)
    with st.form("employee_leave_form", clear_on_submit=True):
        leave_type = st.selectbox("Leave type", Leave.LEAVE_TYPES)

        col1, col2 = st.columns(2)
        with col1:
            start_date = st.date_input(
                "Start date",
                value=date.today(),
                min_value=date.today(),
            )
        with col2:
            end_date = st.date_input(
                "End date",
                value=date.today(),
                min_value=date.today(),
            )

        total_days = (end_date - start_date).days + 1 if end_date >= start_date else 0
        st.caption(f"Total leave days: **{total_days}**")

        reason = st.text_area(
            "Reason for leave",
            placeholder="Enter the reason for requesting leave...",
        )

        submitted = st.form_submit_button(
            "Submit leave request",
            icon=":material/send:",
            type="primary",
            width="stretch",
        )

        if submitted:
            if start_date > end_date:
                st.error("End date cannot be before start date.")
            elif not reason.strip():
                st.error("Please enter a leave reason.")
            else:
                try:
                    leave_id = leave.apply_leave(
                        employee_id,
                        leave_type,
                        start_date.isoformat(),
                        end_date.isoformat(),
                        reason,
                    )
                    st.success(
                        f"Leave request submitted! Leave ID: LEAVE{leave_id:04d} (Status: Pending)"
                    )
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
                except sqlite3.Error as error:
                    st.error(f"Database error: {error}")

    st.space("small")
    st.subheader("My leave summary", icon=":material/summarize:", anchor=False)

    total_req, pending_req, approved_req, rejected_req = leave.get_employee_leave_summary(employee_id)
    with st.grid(4, gap="medium"):
        st.metric("Total requests", total_req, border=True, height="stretch")
        st.metric(":orange[:material/schedule:] Pending", pending_req, border=True, height="stretch")
        st.metric(":green[:material/check_circle:] Approved", approved_req, border=True, height="stretch")
        st.metric(":red[:material/cancel:] Rejected", rejected_req, border=True, height="stretch")

    st.space("small")
    st.subheader("My leave requests & approval status", icon=":material/history:", anchor=False)

    my_leaves = leave.get_employee_leaves(employee_id)
    if my_leaves:
        status_colors = {
            "Approved": "green",
            "Pending": "orange",
            "Rejected": "red",
        }
        leave_rows = []
        for row in my_leaves:
            leave_id, _, _, _, ltype, start, end, lreason, status, applied_at = row
            days = leave.calculate_leave_days(start, end)
            with st.container(border=True):
                with st.container(
                    horizontal=True,
                    horizontal_alignment="distribute",
                    vertical_alignment="center",
                ):
                    st.markdown(f"**LEAVE{leave_id:04d} · {ltype}** ({days} day{'s' if days != 1 else ''})")
                    st.badge(status, color=status_colors.get(status, "blue"))
                st.caption(f"{start} to {end} · Applied: {applied_at}")
                st.write(lreason)

            leave_rows.append({
                "Leave ID": f"LEAVE{leave_id:04d}",
                "Leave Type": ltype,
                "Start Date": start,
                "End Date": end,
                "Total Days": days,
                "Reason": lreason,
                "Status": status,
                "Applied At": applied_at,
            })

        st.dataframe(
            pd.DataFrame(leave_rows),
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("You have not submitted any leave requests yet.", icon=":material/info:")


if user["role"] == "Employee":
    _render_employee_leave_view(user)
    st.stop()

st.caption("Manage employee leave applications and approvals.")

connected_gmail = get_connected_gmail(user["user_id"])
with st.container(border=True):
    with st.container(
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
    ):
        with st.container(horizontal=True, vertical_alignment="center", width="content", gap="small"):
            st.markdown("**:material/mail: Company Gmail Integration**")
            if connected_gmail:
                st.badge(
                    f"Connected · {connected_gmail['gmail_address']}",
                    icon=":material/verified:",
                    color="green",
                )
            else:
                st.badge("Not connected", icon=":material/link_off:", color="orange")

        with st.container(horizontal=True, vertical_alignment="center", width="content", gap="small"):
            if connected_gmail:
                if st.button("Sync leave emails", icon=":material/sync:", type="primary"):
                    try:
                        result = sync_leave_requests_from_gmail(user["user_id"])
                        st.success(
                            f"Synced Gmail inbox: {result['imported']} new leave request(s) imported, "
                            f"{result['skipped']} skipped.",
                            icon=":material/check_circle:",
                        )
                        for err in result["errors"]:
                            st.warning(err)
                        if result["imported"] > 0:
                            st.rerun()
                    except Exception as error:
                        st.error(f"Gmail sync failed: {error}", icon=":material/error:")
                if st.button("Disconnect", icon=":material/link_off:"):
                    disconnect_gmail(user["user_id"])
                    st.rerun()
            elif is_oauth_configured():
                auth_url = build_auth_url(
                    user["user_id"],
                    user.get("company_gmail") or "",
                )
                st.link_button(
                    "Connect Company Gmail",
                    auth_url,
                    icon=":material/open_in_new:",
                    type="primary",
                )
            else:
                st.caption("Configure `[google_oauth]` in Streamlit Secrets to enable Gmail sync.")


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
            width="stretch"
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

col1.metric("Total Requests", total_requests, border=True)
col2.metric("Pending", pending_requests, border=True)
col3.metric("Approved", approved_requests, border=True)
col4.metric("Rejected", rejected_requests, border=True)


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
            width="stretch"
        ):

            try:

                updated = leave.update_leave_status(
                    selected[0],
                    "Approved"
                )

                if updated:
                    if connected_gmail:
                        contact = leave.get_employee_contact(selected[1])
                        if contact and contact[0]:
                            try:
                                send_leave_decision_email(
                                    user["user_id"],
                                    contact[0],
                                    contact[1],
                                    selected[0],
                                    selected[4],
                                    selected[5],
                                    selected[6],
                                    "Approved",
                                )
                            except Exception as mail_err:
                                st.warning(f"Approved in system, but email notification failed: {mail_err}")

                    st.success("Leave approved successfully!")
                    st.rerun()

                else:

                    st.warning("This request has already been processed.")

            except sqlite3.Error as error:

                st.error(f"Approval failed: {error}")

    with col2:

        if st.button(
            "Reject Leave",
            width="stretch"
        ):

            try:

                updated = leave.update_leave_status(
                    selected[0],
                    "Rejected"
                )

                if updated:
                    if connected_gmail:
                        contact = leave.get_employee_contact(selected[1])
                        if contact and contact[0]:
                            try:
                                send_leave_decision_email(
                                    user["user_id"],
                                    contact[0],
                                    contact[1],
                                    selected[0],
                                    selected[4],
                                    selected[5],
                                    selected[6],
                                    "Rejected",
                                )
                            except Exception as mail_err:
                                st.warning(f"Rejected in system, but email notification failed: {mail_err}")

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
            width="stretch",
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

