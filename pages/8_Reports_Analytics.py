
import streamlit as st
import pandas as pd
import plotly.express as px

from models.reports import Reports
from utils.authentication import require_role, logout


st.set_page_config(
    page_title="Reports & Analytics",
    page_icon="📊",
    layout="wide"
)

user = require_role(["Admin", "HR"])
reports = Reports()

st.title("📊 Reports & Analytics")
st.caption("Workforce insights across employees, attendance, leave, payroll and performance.")

# --------------------------------
# EMPLOYEE OVERVIEW
# --------------------------------

total_employees, active_employees, inactive_employees = (
    reports.get_employee_summary()
)

total_employees = total_employees or 0
active_employees = active_employees or 0
inactive_employees = inactive_employees or 0

st.subheader("Workforce Overview")

col1, col2, col3 = st.columns(3)

col1.metric("Total Employees", total_employees)
col2.metric("Active Employees", active_employees)
col3.metric("Inactive Employees", inactive_employees)

st.divider()

# --------------------------------
# DEPARTMENT HEADCOUNT
# --------------------------------

st.subheader("Employees by Department")

department_data = reports.get_department_headcount()

if department_data:
    department_df = pd.DataFrame(
        department_data,
        columns=["Department", "Employee Count"]
    )

    fig = px.bar(
        department_df,
        x="Department",
        y="Employee Count",
        text="Employee Count",
        title="Department-wise Employee Distribution"
    )

    st.plotly_chart(fig, use_container_width=True)

    st.download_button(
        "Download Department Report",
        data=department_df.to_csv(index=False).encode("utf-8"),
        file_name="department_headcount.csv",
        mime="text/csv"
    )
else:
    st.info("No employee data available.")

st.divider()

# --------------------------------
# ATTENDANCE ANALYTICS
# --------------------------------

st.subheader("Attendance Analytics")

attendance_data = reports.get_attendance_summary()

if attendance_data:
    attendance_df = pd.DataFrame(
        attendance_data,
        columns=["Attendance Status", "Count"]
    )

    col1, col2 = st.columns(2)

    with col1:
        fig = px.pie(
            attendance_df,
            names="Attendance Status",
            values="Count",
            title="Attendance Status Distribution",
            hole=0.4
        )

        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.dataframe(
            attendance_df,
            use_container_width=True,
            hide_index=True
        )

    st.download_button(
        "Download Attendance Summary",
        data=attendance_df.to_csv(index=False).encode("utf-8"),
        file_name="attendance_summary.csv",
        mime="text/csv"
    )
else:
    st.info("No attendance records available.")

monthly_attendance = reports.get_monthly_attendance()

if monthly_attendance:
    monthly_attendance_df = pd.DataFrame(
        monthly_attendance,
        columns=["Month", "Present", "Late", "Absent"]
    )

    fig = px.line(
        monthly_attendance_df,
        x="Month",
        y=["Present", "Late", "Absent"],
        markers=True,
        title="Monthly Attendance Trends"
    )

    st.plotly_chart(fig, use_container_width=True)

    st.download_button(
        "Download Monthly Attendance",
        data=monthly_attendance_df.to_csv(index=False).encode("utf-8"),
        file_name="monthly_attendance.csv",
        mime="text/csv"
    )
else:
    st.info("No monthly attendance data available.")

st.divider()

# --------------------------------
# LEAVE ANALYTICS
# --------------------------------

st.subheader("Leave Management Analytics")

leave_data = reports.get_leave_summary()

if leave_data:
    leave_df = pd.DataFrame(
        leave_data,
        columns=["Leave Status", "Request Count"]
    )

    col1, col2 = st.columns(2)

    with col1:
        fig = px.bar(
            leave_df,
            x="Leave Status",
            y="Request Count",
            text="Request Count",
            title="Leave Requests by Status"
        )

        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.dataframe(
            leave_df,
            use_container_width=True,
            hide_index=True
        )

    st.download_button(
        "Download Leave Report",
        data=leave_df.to_csv(index=False).encode("utf-8"),
        file_name="leave_report.csv",
        mime="text/csv"
    )
else:
    st.info("No leave requests available.")

st.divider()

# --------------------------------
# PAYROLL ANALYTICS
# --------------------------------

st.subheader("Payroll Analytics")

total_payroll, paid_payroll, pending_payroll = (
    reports.get_payroll_totals()
)

col1, col2, col3 = st.columns(3)

col1.metric("Total Net Payroll", f"₹{total_payroll:,.2f}")
col2.metric("Paid Payroll", f"₹{paid_payroll:,.2f}")
col3.metric("Pending Payroll", f"₹{pending_payroll:,.2f}")

monthly_payroll = reports.get_monthly_payroll()

if monthly_payroll:
    payroll_df = pd.DataFrame(
        monthly_payroll,
        columns=["Month", "Net Payroll"]
    )

    fig = px.bar(
        payroll_df,
        x="Month",
        y="Net Payroll",
        text_auto=".2s",
        title="Monthly Payroll Expenditure"
    )

    fig.update_layout(
        yaxis_title="Net Payroll (₹)"
    )

    st.plotly_chart(fig, use_container_width=True)

    st.download_button(
        "Download Payroll Report",
        data=payroll_df.to_csv(index=False).encode("utf-8"),
        file_name="monthly_payroll.csv",
        mime="text/csv"
    )
else:
    st.info("No payroll records available.")

st.caption(
    "Payroll totals include all recorded months. "
    "Paid and pending amounts are based on the payment status."
)

st.divider()

# --------------------------------
# PERFORMANCE ANALYTICS
# --------------------------------

st.subheader("Employee Performance Analytics")

performance_data = reports.get_performance_distribution()

if performance_data:
    performance_df = pd.DataFrame(
        performance_data,
        columns=["Rating", "Review Count"]
    )

    performance_df["Rating Label"] = performance_df["Rating"].map({
        1: "1 - Poor",
        2: "2 - Needs Improvement",
        3: "3 - Average",
        4: "4 - Good",
        5: "5 - Excellent"
    })

    fig = px.bar(
        performance_df,
        x="Rating Label",
        y="Review Count",
        text="Review Count",
        title="Performance Rating Distribution"
    )

    st.plotly_chart(fig, use_container_width=True)

    st.download_button(
        "Download Performance Analytics",
        data=performance_df.to_csv(index=False).encode("utf-8"),
        file_name="performance_analytics.csv",
        mime="text/csv"
    )
else:
    st.info("No performance reviews available.")

st.divider()

# --------------------------------
# LOGOUT
# --------------------------------

if st.button("Logout"):
    logout()
