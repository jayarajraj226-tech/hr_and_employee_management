import sqlite3
from datetime import date

import pandas as pd
import streamlit as st

from models.leave import Leave
from models.settings import SystemSettings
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
from utils.permissions import get_authorized_employee_ids
from utils.ui import trigger_heroic_fx


user = require_role(["Admin", "HR", "Manager", "Team Leader", "Employee"])
leave = Leave()

st.title("Leave management", icon=":material/event_note:", anchor=False)


def _render_employee_leave_view(current_user):
    employee_id = current_user.get("employee_id")
    if not employee_id:
        st.error(
            "Your user account is not linked to an employee profile. Please contact HR/Admin.",
            icon=":material/error:",
        )
        st.stop()

    st.caption("Apply for leave, track your leave balances, and check HR approval status.")

    annual_bal, sick_bal, casual_bal = leave.get_leave_balances(employee_id)
    with st.grid(3, gap="medium"):
        st.metric(":blue[:material/beach_access:] Annual balance", f"{annual_bal:.1f} days", border=True, height="stretch")
        st.metric(":orange[:material/medical_services:] Sick balance", f"{sick_bal:.1f} days", border=True, height="stretch")
        st.metric(":violet[:material/event_available:] Casual balance", f"{casual_bal:.1f} days", border=True, height="stretch")

    hr_gmail = get_active_hr_gmail()
    if hr_gmail:
        st.info(
            f"You can also email leave requests to **{hr_gmail}** from your registered work email.",
            icon=":material/mail:",
        )

    st.subheader("Request leave", icon=":material/add_circle:", anchor=False)
    with st.form("employee_leave_form", clear_on_submit=True):
        leave_type = st.selectbox("Leave type", leave.get_leave_types())

        col1, col2 = st.columns(2)
        with col1:
            start_date = st.date_input("Start date", value=date.today(), min_value=date.today())
        with col2:
            end_date = st.date_input("End date", value=date.today(), min_value=date.today())

        total_days = (end_date - start_date).days + 1 if end_date >= start_date else 0
        st.caption(f"Total leave days: **{total_days}**")

        reason = st.text_area(
            "Reason for leave",
            placeholder="Enter the reason for requesting leave...",
        )
        attachment = st.file_uploader(
            "Supporting document (optional)",
            type=["pdf", "png", "jpg", "jpeg"],
        )

        if st.form_submit_button("Submit leave request", icon=":material/send:", type="primary", width="stretch"):
            if start_date > end_date:
                st.error("End date cannot be before start date.")
            elif not reason.strip():
                st.error("Please enter a leave reason.")
            else:
                try:
                    att_name = attachment.name if attachment else None
                    att_bytes = attachment.getvalue() if attachment else None
                    leave_id = leave.apply_leave(
                        employee_id,
                        leave_type,
                        start_date.isoformat(),
                        end_date.isoformat(),
                        reason,
                        attachment_name=att_name,
                        attachment_data=att_bytes,
                        actor_user_id=current_user["user_id"],
                    )
                    trigger_heroic_fx(
                        f"Leave request LEAVE{leave_id:04d} submitted!",
                        effect="balloons",
                        icon=":material/send:",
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
        status_colors = {"Approved": "green", "Pending": "orange", "Rejected": "red"}
        leave_rows = []
        for row in my_leaves:
            leave_id, _, _, _, ltype, start, end, lreason, status, applied_at, note = row
            days = leave.calculate_leave_days(start, end)
            with st.container(border=True):
                with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
                    st.markdown(f"**LEAVE{leave_id:04d} · {ltype}** ({days} day{'s' if days != 1 else ''})")
                    st.badge(status, color=status_colors.get(status, "blue"))
                st.caption(f"{start} to {end} · Applied: {applied_at}")
                st.write(lreason)
                if note:
                    st.caption(f"Approver note: {note}")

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

        st.dataframe(pd.DataFrame(leave_rows), width="stretch", hide_index=True)
    else:
        st.info("You have not submitted any leave requests yet.", icon=":material/info:")


if user["role"] == "Employee":
    _render_employee_leave_view(user)
    st.stop()


# ==================================================
# MANAGER / TEAM LEADER / HR / ADMIN VIEW
# ==================================================

allowed_ids = get_authorized_employee_ids(user)
is_hr_admin = user["role"] in ("Admin", "HR")
policy = SystemSettings.get_setting("leave_approval_policy", "HR_ONLY")
can_approve = is_hr_admin or (policy == "MANAGER_OR_HR" and user["role"] in ("Manager", "Team Leader"))

if is_hr_admin:
    st.caption("Review and approve/reject employee leave requests.")
else:
    st.caption(f"Team leave overview for your {user['role']} scope (Policy: {policy}).")

connected_gmail = get_connected_gmail(user["user_id"]) if is_hr_admin else None
if is_hr_admin:
    with st.container(border=True):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            with st.container(horizontal=True, vertical_alignment="center", width="content", gap="small"):
                st.markdown("**:material/mail: Company Gmail Integration**")
                if connected_gmail:
                    st.badge(f"Connected · {connected_gmail['gmail_address']}", icon=":material/verified:", color="green")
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
                    auth_url = build_auth_url(user["user_id"], user.get("company_gmail") or "")
                    st.link_button("Connect Company Gmail", auth_url, icon=":material/open_in_new:", type="primary")
                else:
                    st.caption("Configure `[google_oauth]` in Streamlit Secrets to enable Gmail sync.")

employees = leave.get_employees(allowed_ids)
employee_options = {f"EMP{row[0]:04d} - {row[1]} {row[2]}": row[0] for row in employees}

st.header("Leave Overview")
total_requests, pending_requests, approved_requests, rejected_requests = leave.get_leave_summary(allowed_ids)
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Requests", total_requests, border=True)
col2.metric("Pending", pending_requests, border=True)
col3.metric("Approved", approved_requests, border=True)
col4.metric("Rejected", rejected_requests, border=True)

st.divider()

if can_approve:
    st.header("Leave Approval Management")
    pending_leaves = leave.get_pending_leaves(allowed_ids)

    if pending_leaves:
        pending_options = {
            f"LEAVE{row[0]:04d} - {row[2]} {row[3]} ({row[4]})": row
            for row in pending_leaves
        }
        selected_request = st.selectbox("Select Pending Leave Request", list(pending_options.keys()))
        selected = pending_options[selected_request]

        col1, col2 = st.columns(2)
        with col1:
            st.write(f"**Employee:** {selected[2]} {selected[3]}")
            st.write(f"**Leave Type:** {selected[4]}")
            st.write(f"**Start Date:** {selected[5]}")
            st.write(f"**End Date:** {selected[6]}")
        with col2:
            days = leave.calculate_leave_days(selected[5], selected[6])
            st.write(f"**Total Days:** {days}")
            st.write(f"**Reason:** {selected[7]}")
            st.write(f"**Status:** {selected[8]}")

        decision_note = st.text_input("Decision note (optional)", placeholder="Add a note for the employee...")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Approve Leave", type="primary", width="stretch"):
                updated = leave.update_leave_status(
                    selected[0],
                    "Approved",
                    approver_id=user["user_id"],
                    approver_role=user["role"],
                    decision_note=decision_note,
                )
                if updated:
                    if connected_gmail:
                        contact = leave.get_employee_contact(selected[1])
                        if contact and contact[0]:
                            try:
                                send_leave_decision_email(
                                    user["user_id"], contact[0], contact[1],
                                    selected[0], selected[4], selected[5], selected[6], "Approved",
                                )
                            except Exception as mail_err:
                                st.warning(f"Approved in system, but email notification failed: {mail_err}")
                    trigger_heroic_fx(
                        f"LEAVE{selected[0]:04d} approved for {selected[2]} {selected[3]}!",
                        effect="balloons",
                        icon=":material/verified:",
                    )
                    st.rerun()
                else:
                    st.warning("This request has already been processed.")

        with col2:
            if st.button("Reject Leave", width="stretch"):
                updated = leave.update_leave_status(
                    selected[0],
                    "Rejected",
                    approver_id=user["user_id"],
                    approver_role=user["role"],
                    decision_note=decision_note,
                )
                if updated:
                    if connected_gmail:
                        contact = leave.get_employee_contact(selected[1])
                        if contact and contact[0]:
                            try:
                                send_leave_decision_email(
                                    user["user_id"], contact[0], contact[1],
                                    selected[0], selected[4], selected[5], selected[6], "Rejected",
                                )
                            except Exception as mail_err:
                                st.warning(f"Rejected in system, but email notification failed: {mail_err}")
                    trigger_heroic_fx(
                        f"LEAVE{selected[0]:04d} rejected.",
                        effect="toast",
                        icon=":material/cancel:",
                    )
                    st.rerun()
                else:
                    st.warning("This request has already been processed.")
    else:
        st.info("There are no pending leave requests.")

    st.divider()

st.header("Employee Leave History")
all_leaves = leave.get_all_leaves(allowed_ids)

if all_leaves:
    status_filter = st.selectbox("Filter by Status", ["All", "Pending", "Approved", "Rejected"])
    employee_filter = st.selectbox(
        "Filter by Employee",
        ["All Employees"] + list(employee_options.keys()),
        key="leave_employee_filter",
    )

    filtered_leaves = all_leaves
    if status_filter != "All":
        filtered_leaves = [row for row in filtered_leaves if row[8] == status_filter]
    if employee_filter != "All Employees":
        selected_id = employee_options[employee_filter]
        filtered_leaves = [row for row in filtered_leaves if row[1] == selected_id]

    if filtered_leaves:
        leave_data = []
        for row in filtered_leaves:
            days = leave.calculate_leave_days(row[5], row[6])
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
                "Applied At": row[9],
                "Note": row[11] or "-",
            })

        df = pd.DataFrame(leave_data)
        st.dataframe(df, width="stretch", hide_index=True)
        st.download_button(
            "Download Leave Report",
            data=df.to_csv(index=False).encode("utf-8"),
            file_name="leave_report.csv",
            mime="text/csv",
        )
    else:
        st.info("No leave records match your filters.")
else:
    st.info("No leave applications found.")
