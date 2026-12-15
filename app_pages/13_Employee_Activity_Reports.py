import io
from contextlib import closing
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from database import get_connection
from models.department import Department
from utils.authentication import require_role


user = require_role(["Admin", "HR"])

st.title("Employee activity & productivity reports", icon=":material/monitoring:", anchor=False)
st.caption("Consolidated HR report across attendance, 8-hour compliance, leave, tasks, and performance evaluations.")

today_d = date.today()
c1, c2, c3 = st.columns(3)
with c1:
    start_dt = st.date_input("From date", value=today_d.replace(day=1))
with c2:
    end_dt = st.date_input("To date", value=today_d)
with c3:
    depts = Department().get_all_departments()
    dept_opts = {"All Departments": None}
    for d in depts:
        dept_opts[d[1]] = d[0]
    sel_dept = st.selectbox("Department", list(dept_opts.keys()))
    dept_id = dept_opts[sel_dept]

with closing(get_connection()) as conn:
    cursor = conn.cursor()
    emp_query = """
        SELECT
            e.employee_id,
            e.first_name || ' ' || e.last_name AS full_name,
            COALESCE(d.department_name, 'Unassigned') AS department,
            COALESCE(e.job_title, '-') AS job_title,
            COALESCE(m.full_name, m.username, 'Unassigned') AS manager_name,
            COALESCE(tl.full_name, tl.username, 'Unassigned') AS tl_name
        FROM employees e
        LEFT JOIN departments d ON e.department_id = d.department_id
        LEFT JOIN users m ON e.manager_id = m.user_id
        LEFT JOIN users tl ON e.team_leader_id = tl.user_id
        WHERE e.employment_status = 'Active'
    """
    params = []
    if dept_id is not None:
        emp_query += " AND e.department_id = ?"
        params.append(dept_id)
    emp_query += " ORDER BY e.employee_id"
    employees = cursor.execute(emp_query, tuple(params)).fetchall()

    if not employees:
        st.info("No active employees found for the selected filter.", icon=":material/info:")
        st.stop()

    report_rows = []
    s_iso, e_iso = start_dt.isoformat(), end_dt.isoformat()

    for emp_id, full_name, dept_name, job_title, mgr_name, tl_name in employees:
        att = cursor.execute(
            """
            SELECT
                SUM(CASE WHEN status IN ('Present', 'Late') THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'Late' THEN 1 ELSE 0 END),
                COALESCE(SUM(total_hours), 0),
                AVG(CASE WHEN total_hours IS NOT NULL THEN total_hours END),
                SUM(CASE WHEN work_status = 'Shortfall' THEN 1 ELSE 0 END),
                SUM(CASE WHEN check_in IS NOT NULL AND check_out IS NULL THEN 1 ELSE 0 END)
            FROM attendance
            WHERE employee_id = ? AND attendance_date BETWEEN ? AND ?
            """,
            (emp_id, s_iso, e_iso),
        ).fetchone()

        lv = cursor.execute(
            """
            SELECT
                COUNT(*),
                SUM(CASE WHEN status = 'Approved' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'Rejected' THEN 1 ELSE 0 END)
            FROM leaves
            WHERE employee_id = ? AND start_date BETWEEN ? AND ?
            """,
            (emp_id, s_iso, e_iso),
        ).fetchone()

        tsk = cursor.execute(
            """
            SELECT
                COUNT(*),
                SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'Assigned' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'In Progress' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'Overdue' THEN 1 ELSE 0 END)
            FROM tasks
            WHERE assigned_to = ?
            """,
            (emp_id,),
        ).fetchone()

        tl_rating_row = cursor.execute(
            """
            SELECT AVG(overall_rating)
            FROM performance_reviews
            WHERE employee_id = ? AND reviewer_role = 'Team Leader'
            """,
            (emp_id,),
        ).fetchone()

        mgr_rating_row = cursor.execute(
            """
            SELECT AVG(overall_rating)
            FROM performance_reviews
            WHERE employee_id = ? AND reviewer_role = 'Manager'
            """,
            (emp_id,),
        ).fetchone()

        latest_fb = cursor.execute(
            """
            SELECT overall_rating, feedback
            FROM performance_reviews
            WHERE employee_id = ?
            ORDER BY submitted_at DESC
            LIMIT 1
            """,
            (emp_id,),
        ).fetchone()

        total_tasks = tsk[0] or 0
        comp_tasks = tsk[1] or 0
        comp_pct = round((comp_tasks / total_tasks) * 100, 1) if total_tasks > 0 else None

        tl_avg = round(tl_rating_row[0], 2) if tl_rating_row and tl_rating_row[0] is not None else None
        mgr_avg = round(mgr_rating_row[0], 2) if mgr_rating_row and mgr_rating_row[0] is not None else None
        overall_avg = round(latest_fb[0], 2) if latest_fb and latest_fb[0] is not None else None

        report_rows.append({
            "Employee ID": f"EMP{emp_id:04d}",
            "Employee Name": full_name,
            "Department": dept_name,
            "Job Title": job_title,
            "Manager": mgr_name,
            "Team Leader": tl_name,
            "Days Present": att[0] or 0,
            "Days Absent": att[1] or 0,
            "Late Arrivals": att[2] or 0,
            "Total Hours": round(att[3] or 0, 2),
            "Avg Daily Hours": round(att[4], 2) if att[4] is not None else 0.0,
            "Shortfall Days (<8h)": att[5] or 0,
            "Incomplete Records": att[6] or 0,
            "Leave Requests": lv[0] or 0,
            "Approved Leaves": lv[1] or 0,
            "Pending Leaves": lv[2] or 0,
            "Rejected Leaves": lv[3] or 0,
            "Total Tasks": total_tasks,
            "Completed Tasks": comp_tasks,
            "Pending Tasks": tsk[2] or 0,
            "In-Progress Tasks": tsk[3] or 0,
            "Overdue Tasks": tsk[4] or 0,
            "Task Completion %": f"{comp_pct}%" if comp_pct is not None else "No Tasks",
            "TL Rating": f"{tl_avg}/5" if tl_avg is not None else "Not Reviewed",
            "Manager Rating": f"{mgr_avg}/5" if mgr_avg is not None else "Not Reviewed",
            "Latest Overall": f"{overall_avg}/5" if overall_avg is not None else "Not Reviewed",
            "Latest Feedback": latest_fb[1] if latest_fb else "Not Reviewed",
        })

df = pd.DataFrame(report_rows)

with st.grid(4, gap="medium"):
    st.metric("Employees in report", len(df), border=True, height="stretch")
    st.metric(":orange[:material/hourglass_bottom:] Total shortfall days", int(df["Shortfall Days (<8h)"].sum()), border=True, height="stretch")
    st.metric(":red[:material/warning:] Total overdue tasks", int(df["Overdue Tasks"].sum()), border=True, height="stretch")
    st.metric(":green[:material/task_alt:] Total completed tasks", int(df["Completed Tasks"].sum()), border=True, height="stretch")

st.space("small")
st.subheader("Consolidated employee activity table", icon=":material/table_chart:", anchor=False)
st.dataframe(df, width="stretch", hide_index=True)

dl1, dl2 = st.columns(2)
with dl1:
    st.download_button(
        "Export CSV",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name=f"employee_activity_{s_iso}_{e_iso}.csv",
        mime="text/csv",
        icon=":material/download:",
        width="stretch",
    )
with dl2:
    try:
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Activity Report")
        st.download_button(
            "Export Excel (.xlsx)",
            data=buf.getvalue(),
            file_name=f"employee_activity_{s_iso}_{e_iso}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            icon=":material/table_view:",
            width="stretch",
        )
    except ImportError:
        st.caption("Install `openpyxl` for Excel export.")

st.space("small")
st.subheader("Employees needing attention", icon=":material/priority_high:", anchor=False)
attention_df = df[
    (df["Shortfall Days (<8h)"] > 0)
    | (df["Incomplete Records"] > 0)
    | (df["Overdue Tasks"] > 0)
]
if not attention_df.empty:
    st.dataframe(
        attention_df[
            [
                "Employee ID",
                "Employee Name",
                "Department",
                "Shortfall Days (<8h)",
                "Incomplete Records",
                "Overdue Tasks",
                "Latest Overall",
            ]
        ],
        width="stretch",
        hide_index=True,
    )
else:
    st.success("No employees currently flagged for attendance shortfalls, incomplete check-outs, or overdue tasks.", icon=":material/check_circle:")
