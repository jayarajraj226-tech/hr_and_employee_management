
import streamlit as st
import pandas as pd
import sqlite3

from datetime import date

from models.payroll import Payroll
from utils.authentication import require_role, logout


# ==================================================
# 1. PAGE CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="Payroll Management",
    page_icon="💰",
    layout="wide"
)

user = require_role(["Admin", "HR"])

payroll = Payroll()

st.title("💰 Payroll Management")
st.caption("Manage employee salaries and monthly payroll.")


# ==================================================
# 2. LOAD EMPLOYEES
# ==================================================

employees = payroll.get_employees()

employee_options = {
    f"EMP{row[0]:04d} - {row[1]} {row[2]}": row
    for row in employees
}


# ==================================================
# 3. PROCESS PAYROLL
# ==================================================

st.header("Process Monthly Payroll")

if not employees:

    st.warning("No active employees found.")

else:

    with st.form("payroll_form"):

        selected_employee = st.selectbox(
            "Select Employee",
            list(employee_options.keys())
        )

        selected = employee_options[selected_employee]

        employee_id = selected[0]
        employee_salary = float(selected[3])

        st.info(
            f"Employee: {selected[1]} {selected[2]} | "
            f"Monthly Salary: ₹{employee_salary:,.2f}"
        )

        current_date = date.today()

        col1, col2 = st.columns(2)

        with col1:

            salary_month = st.date_input(
                "Payroll Month",
                value=current_date.replace(day=1),
                min_value=date(2000, 1, 1),
                max_value=current_date.replace(day=1)
            )

            basic_salary = st.number_input(
                "Basic Salary (₹)",
                min_value=0.0,
                value=employee_salary,
                step=1000.0
            )

            allowances = st.number_input(
                "Allowances (₹)",
                min_value=0.0,
                value=0.0,
                step=500.0
            )

        with col2:

            deductions = st.number_input(
                "Deductions (₹)",
                min_value=0.0,
                value=0.0,
                step=500.0
            )

            estimated_salary = (
                basic_salary + allowances - deductions
            )

            st.metric(
                "Estimated Net Salary",
                f"₹{estimated_salary:,.2f}"
            )

        submitted = st.form_submit_button(
            "Generate Payroll",
            use_container_width=True
        )

        if submitted:

            if basic_salary <= 0:

                st.error("Basic salary must be greater than zero.")

            elif estimated_salary < 0:

                st.error("Net salary cannot be negative.")

            else:

                try:

                    month_value = salary_month.strftime("%Y-%m")

                    payroll_id = payroll.process_payroll(
                        employee_id,
                        month_value,
                        basic_salary,
                        allowances,
                        deductions
                    )

                    st.success(
                        f"Payroll generated successfully! "
                        f"Payroll ID: PAY{payroll_id:04d}"
                    )

                    st.rerun()

                except sqlite3.IntegrityError:

                    st.error(
                        "Payroll already exists for this employee "
                        "and month."
                    )

                except ValueError as error:

                    st.error(str(error))

                except sqlite3.Error as error:

                    st.error(f"Payroll error: {error}")


st.divider()


# ==================================================
# 4. PAYROLL OVERVIEW
# ==================================================

st.header("Payroll Overview")

summary = payroll.get_payroll_summary()

total_payroll = summary[0]
paid_payroll = summary[1]
pending_payroll = summary[2]
total_salary = summary[3]

col1, col2, col3, col4 = st.columns(4)

col1.metric("Total Payroll Records", total_payroll)
col2.metric("Paid Records", paid_payroll)
col3.metric("Pending Records", pending_payroll)

col4.metric(
    "Total Net Payroll",
    f"₹{total_salary:,.2f}"
)


st.divider()


# ==================================================
# 5. PAYROLL RECORDS
# ==================================================

st.header("Payroll Records")

all_payroll = payroll.get_all_payroll()

if all_payroll:

    status_filter = st.selectbox(
        "Filter Payment Status",
        ["All", "Paid", "Pending"]
    )

    employee_filter = st.selectbox(
        "Filter Employee",
        ["All Employees"] + list(employee_options.keys()),
        key="payroll_employee_filter"
    )

    filtered_payroll = all_payroll

    if status_filter != "All":

        filtered_payroll = [
            row for row in filtered_payroll
            if row[11] == status_filter
        ]

    if employee_filter != "All Employees":

        selected_id = employee_options[employee_filter][0]

        filtered_payroll = [
            row for row in filtered_payroll
            if row[1] == selected_id
        ]

    if filtered_payroll:

        payroll_data = []

        for row in filtered_payroll:

            payroll_data.append({
                "Payroll ID": f"PAY{row[0]:04d}",
                "Employee ID": f"EMP{row[1]:04d}",
                "Employee Name": f"{row[2]} {row[3]}",
                "Job Title": row[4] or "",
                "Department": row[5] or "Unassigned",
                "Salary Month": row[6],
                "Basic Salary": row[7],
                "Allowances": row[8],
                "Deductions": row[9],
                "Net Salary": row[10],
                "Payment Status": row[11]
            })

        df = pd.DataFrame(payroll_data)

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Basic Salary": st.column_config.NumberColumn(
                    format="₹%.2f"
                ),
                "Allowances": st.column_config.NumberColumn(
                    format="₹%.2f"
                ),
                "Deductions": st.column_config.NumberColumn(
                    format="₹%.2f"
                ),
                "Net Salary": st.column_config.NumberColumn(
                    format="₹%.2f"
                )
            }
        )

        csv_data = df.to_csv(index=False).encode("utf-8")

        st.download_button(
            "Download Payroll Report",
            data=csv_data,
            file_name="payroll_report.csv",
            mime="text/csv"
        )

    else:

        st.info("No payroll records match your filters.")

else:

    st.info("No payroll records available.")


st.divider()


# ==================================================
# 6. UPDATE PAYMENT STATUS
# ==================================================

st.header("Update Payment Status")

pending_records = [
    row for row in all_payroll
    if row[11] == "Pending"
]

if pending_records:

    pending_options = {
        (
            f"PAY{row[0]:04d} - "
            f"{row[2]} {row[3]} - "
            f"{row[6]}"
        ): row[0]
        for row in pending_records
    }

    selected_payment = st.selectbox(
        "Select Pending Payroll",
        list(pending_options.keys())
    )

    if st.button(
        "Mark Salary as Paid",
        type="primary"
    ):

        try:

            updated = payroll.update_payment_status(
                pending_options[selected_payment],
                "Paid"
            )

            if updated:

                st.success("Payment status updated successfully!")

                st.rerun()

            else:

                st.warning("Payroll record was already processed.")

        except sqlite3.Error as error:

            st.error(f"Payment update failed: {error}")

else:

    st.info("No pending payroll payments.")


st.divider()


# ==================================================
# 7. EMPLOYEE PAYROLL HISTORY
# ==================================================

st.header("Employee Payroll History")

if employees:

    history_employee = st.selectbox(
        "Select Employee",
        list(employee_options.keys()),
        key="history_employee"
    )

    history_employee_id = employee_options[history_employee][0]

    history = payroll.get_employee_payroll(
        history_employee_id
    )

    if history:

        history_data = []

        for row in history:

            history_data.append({
                "Payroll ID": f"PAY{row[0]:04d}",
                "Salary Month": row[1],
                "Basic Salary": row[2],
                "Allowances": row[3],
                "Deductions": row[4],
                "Net Salary": row[5],
                "Payment Status": row[6]
            })

        history_df = pd.DataFrame(history_data)

        st.dataframe(
            history_df,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No payroll history found for this employee.")


# ==================================================
# 8. LOGOUT
# ==================================================

st.divider()

if st.button("Logout"):
    logout()
