import io
import sqlite3
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from models.attendance import Attendance
from models.department import Department
from models.employee import Employee
from utils.authentication import require_role
from utils.permissions import get_authorized_employee_ids
from utils.ui import trigger_heroic_fx


user = require_role(["Admin", "HR", "Manager", "Team Leader", "Employee"])
attendance = Attendance()

st.title("Attendance management", icon=":material/event_available:", anchor=False)


def _records_to_df(records):
    rows = []
    for rec in records:
        (
            att_id,
            emp_id,
            first,
            last,
            dept,
            att_date,
            cin,
            cout,
            status,
            total_hrs,
            req_hrs,
            shortfall,
            work_status,
            break_mins,
        ) = rec
        rows.append({
            "Employee ID": f"EMP{emp_id:04d}",
            "Employee Name": f"{first} {last}",
            "Department": dept or "Unassigned",
            "Date": att_date,
            "Check-In": cin or "-",
            "Check-Out": cout or "-",
            "Total Hours": f"{total_hrs:.2f}" if total_hrs is not None else "-",
            "Required Hours": f"{float(req_hrs):.2f}",
            "Shortfall Hours": f"{shortfall:.2f}" if shortfall is not None else "-",
            "Attendance Status": status,
            "Work Rule Status": work_status,
            "Break (min)": break_mins,
        })
    return pd.DataFrame(rows)


def _excel_bytes(df):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Attendance")
    return buf.getvalue()


def _render_employee_attendance(current_user):
    emp_id = current_user.get("employee_id")
    if not emp_id:
        st.error("Your account is not linked to an employee profile.", icon=":material/error:")
        st.stop()

    emp_model = Employee()
    emp_row = emp_model.get_employee_by_id(emp_id) if hasattr(emp_model, "get_employee_by_id") else None
    emp_name = f"{emp_row[1]} {emp_row[2]}" if emp_row else current_user.get("full_name", current_user["username"])

    now = attendance._company_now()
    req_hours, break_mins, _ = attendance._policy()
    today_rec = attendance.get_today_record(emp_id)

    st.caption(f"Daily check-in & check-out · Mandatory {req_hours:.0f}-hour workday ({now.tzinfo})")

    with st.container(border=True):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            with st.container(gap=None):
                st.subheader(f"{emp_name}", anchor=False)
                st.caption(f"EMP{emp_id:04d} · {now.strftime('%A, %d %B %Y')} · Current Time: **{now.strftime('%I:%M:%S %p')}**")
            if today_rec:
                work_status = today_rec[8] or "Checked In"
                badge_color = "green" if work_status == "Completed" else ("orange" if work_status == "Shortfall" else "blue")
                st.badge(work_status, color=badge_color)
            else:
                st.badge("Not Checked In", color="gray")

        cin_str = today_rec[2] if today_rec else None
        cout_str = today_rec[3] if today_rec else None
        att_status = today_rec[4] if today_rec else "Not Checked In"
        total_hrs = today_rec[5] if today_rec else None

        elapsed_hrs = 0.0
        if cin_str and not cout_str:
            in_dt = datetime.strptime(f"{now.strftime('%Y-%m-%d')} {cin_str}", "%Y-%m-%d %H:%M:%S")
            in_dt = in_dt.replace(tzinfo=now.tzinfo)
            elapsed_hrs = max(0.0, round((now - in_dt).total_seconds() / 3600.0 - (break_mins / 60.0), 2))
        elif total_hrs is not None:
            elapsed_hrs = float(total_hrs)

        remaining_hrs = max(0.0, round(req_hours - elapsed_hrs, 2))

        with st.grid(4, gap="medium"):
            st.metric("Check-in time", cin_str or "—", border=True, height="stretch")
            st.metric("Check-out time", cout_str or "—", border=True, height="stretch")
            st.metric("Working hours", f"{elapsed_hrs:.2f} hrs", border=True, height="stretch")
            st.metric(
                f"Remaining (of {req_hours:.0f}h)",
                f"{remaining_hrs:.2f} hrs",
                border=True,
                height="stretch",
            )

        st.space("small")
        col1, col2 = st.columns(2)
        with col1:
            if st.button(
                "Check In",
                icon=":material/login:",
                type="primary",
                width="stretch",
                disabled=bool(today_rec),
            ):
                try:
                    status = attendance.check_in(emp_id, actor_user_id=current_user["user_id"])
                    trigger_heroic_fx(f"Checked in! Status: {status}", effect="balloons", icon=":material/login:")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error("You have already checked in today.")
                except Exception as err:
                    st.error(f"Check-in failed: {err}")

        with col2:
            can_checkout = bool(today_rec and cin_str and not cout_str)
            if st.button(
                "Check Out",
                icon=":material/logout:",
                width="stretch",
                disabled=not can_checkout,
            ):
                res = attendance.check_out(emp_id, actor_user_id=current_user["user_id"])
                if res:
                    if res["work_status"] == "Shortfall":
                        trigger_heroic_fx(
                            f"Checked out ({res['total_hours']:.2f}h · Shortfall: {res['shortfall_hours']:.2f}h)",
                            effect="toast",
                            icon=":material/logout:",
                        )
                    else:
                        trigger_heroic_fx(
                            f"Checked out! Completed {res['total_hours']:.2f} working hours.",
                            effect="balloons",
                            icon=":material/verified:",
                        )
                    st.rerun()
                else:
                    st.warning("Unable to check out. Please check in first.")

    st.space("small")
    st.subheader("My attendance history", icon=":material/history:", anchor=False)
    my_records = attendance.get_attendance_records(employee_id=emp_id)
    if my_records:
        st.dataframe(_records_to_df(my_records), width="stretch", hide_index=True)
    else:
        st.info("No attendance records yet.", icon=":material/info:")


if user["role"] == "Employee":
    _render_employee_attendance(user)
    st.stop()


# ==================================================
# MANAGER / TEAM LEADER / HR / ADMIN VIEW
# ==================================================

allowed_ids = get_authorized_employee_ids(user)
is_hr_admin = user["role"] in ("Admin", "HR")

if is_hr_admin:
    st.caption("Company-wide daily attendance, 8-hour rule monitoring, and exportable HR reports.")
else:
    st.caption(f"Team attendance overview for your assigned {user['role']} scope.")

employees = attendance.get_employees()
if allowed_ids is not None:
    employees = [e for e in employees if e[0] in allowed_ids]

if is_hr_admin and employees:
    employee_options = {f"EMP{r[0]:04d} - {r[1]} {r[2]}": r[0] for r in employees}

    with st.expander("Quick Check-In / Check-Out & Mark Absent", icon=":material/edit_calendar:"):
        selected_employee = st.selectbox("Select employee", list(employee_options.keys()), key="att_emp_sel")
        sel_emp_id = employee_options[selected_employee]
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Check In", icon=":material/login:", type="primary", width="stretch"):
                try:
                    status = attendance.check_in(sel_emp_id, actor_user_id=user["user_id"])
                    st.success(f"Check-in recorded ({status})")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error("Attendance already recorded for this employee today.")
        with c2:
            if st.button("Check Out", icon=":material/logout:", width="stretch"):
                res = attendance.check_out(sel_emp_id, actor_user_id=user["user_id"])
                if res:
                    st.success(f"Checked out ({res['total_hours']:.2f}h — {res['work_status']})")
                    st.rerun()
                else:
                    st.warning("No active check-in found for today.")

        st.divider()
        absent_col1, absent_col2 = st.columns([2, 1], vertical_alignment="bottom")
        with absent_col1:
            absent_date = st.date_input("Absent date", value=date.today(), key="att_absent_date")
        with absent_col2:
            if st.button("Mark Absent", width="stretch"):
                try:
                    attendance.mark_absent(sel_emp_id, absent_date.isoformat(), actor_user_id=user["user_id"])
                    st.warning("Employee marked absent.")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error("Attendance already exists for that date.")

st.subheader("Today's attendance summary", icon=":material/summarize:", anchor=False)
today_iso = attendance._company_now().strftime("%Y-%m-%d")
total, present, late, absent, shortfall_cnt, incomplete_cnt = attendance.get_attendance_summary(
    today_iso, employee_ids=allowed_ids
)
with st.grid(3, gap="medium"):
    st.metric("Present today", present, border=True, height="stretch")
    st.metric(":orange[:material/schedule:] Late today", late, border=True, height="stretch")
    st.metric(":red[:material/person_off:] Absent today", absent, border=True, height="stretch")
    st.metric(":orange[:material/hourglass_bottom:] Shortfall (< 8h)", shortfall_cnt, border=True, height="stretch")
    st.metric(":blue[:material/pending:] Incomplete check-out", incomplete_cnt, border=True, height="stretch")
    st.metric("Total records today", total, border=True, height="stretch")

st.space("small")
st.subheader("Attendance reports & filters", icon=":material/filter_alt:", anchor=False)

period_mode = st.segmented_control(
    "Report period",
    ["Daily", "Weekly", "Monthly", "Custom"],
    default="Monthly",
    required=True,
)
today_d = attendance._company_now().date()
if period_mode == "Daily":
    start_default, end_default = today_d, today_d
elif period_mode == "Weekly":
    start_default, end_default = today_d - timedelta(days=6), today_d
elif period_mode == "Monthly":
    start_default, end_default = today_d.replace(day=1), today_d
else:
    start_default, end_default = today_d - timedelta(days=30), today_d

f1, f2, f3, f4 = st.columns(4)
with f1:
    filter_start = st.date_input("From date", value=start_default)
with f2:
    filter_end = st.date_input("To date", value=end_default)
with f3:
    emp_filter_opts = {"All Employees": None}
    for e in employees:
        emp_filter_opts[f"EMP{e[0]:04d} - {e[1]} {e[2]}"] = e[0]
    sel_emp_label = st.selectbox("Employee", list(emp_filter_opts.keys()))
    filter_emp_id = emp_filter_opts[sel_emp_label]
with f4:
    dept_filter_id = None
    if is_hr_admin:
        depts = Department().get_all_departments()
        dept_opts = {"All Departments": None}
        for d in depts:
            dept_opts[d[1]] = d[0]
        sel_dept_label = st.selectbox("Department", list(dept_opts.keys()))
        dept_filter_id = dept_opts[sel_dept_label]
    else:
        st.caption("Scoped to your team")

c_flag1, c_flag2 = st.columns(2)
with c_flag1:
    only_shortfall = st.checkbox("Only shortfall (< 8 hours)")
with c_flag2:
    only_incomplete = st.checkbox("Only incomplete (forgot check-out)")

records = attendance.get_attendance_records(
    start_date=filter_start.isoformat(),
    end_date=filter_end.isoformat(),
    employee_id=filter_emp_id,
    department_id=dept_filter_id,
    employee_ids=allowed_ids,
    only_shortfall=only_shortfall,
    only_incomplete=only_incomplete,
)

if records:
    df = _records_to_df(records)
    st.dataframe(df, width="stretch", hide_index=True)

    if is_hr_admin:
        dl1, dl2 = st.columns(2)
        with dl1:
            st.download_button(
                "Export CSV",
                data=df.to_csv(index=False).encode("utf-8"),
                file_name=f"attendance_{filter_start}_{filter_end}.csv",
                mime="text/csv",
                icon=":material/download:",
                width="stretch",
            )
        with dl2:
            try:
                xlsx_data = _excel_bytes(df)
                st.download_button(
                    "Export Excel (.xlsx)",
                    data=xlsx_data,
                    file_name=f"attendance_{filter_start}_{filter_end}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    icon=":material/table_view:",
                    width="stretch",
                )
            except ImportError:
                st.caption("Install `openpyxl` for Excel export.")
else:
    st.info("No attendance records match the selected filters.", icon=":material/info:")
