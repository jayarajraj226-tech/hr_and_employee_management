
from contextlib import closing
from database import get_connection


class Payroll:

    # ------------------------------------------
    # GET ACTIVE EMPLOYEES
    # ------------------------------------------

    def get_employees(self):

        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                SELECT employee_id, first_name, last_name, salary
                FROM employees
                WHERE employment_status = 'Active'
                ORDER BY first_name
            """)

            return cursor.fetchall()

    # ------------------------------------------
    # CALCULATE NET SALARY
    # ------------------------------------------

    def calculate_salary(
        self,
        basic_salary,
        allowances,
        deductions
    ):

        if basic_salary <= 0:
            raise ValueError("Basic salary must be greater than zero.")

        if allowances < 0 or deductions < 0:
            raise ValueError("Allowances and deductions cannot be negative.")

        net_salary = basic_salary + allowances - deductions

        if net_salary < 0:
            raise ValueError("Net salary cannot be negative.")

        return net_salary

    # ------------------------------------------
    # PROCESS MONTHLY PAYROLL
    # ------------------------------------------

    def process_payroll(
        self,
        employee_id,
        salary_month,
        basic_salary,
        allowances,
        deductions
    ):

        net_salary = self.calculate_salary(
            basic_salary,
            allowances,
            deductions
        )

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO payroll (
                    employee_id,
                    salary_month,
                    basic_salary,
                    allowances,
                    deductions,
                    net_salary,
                    payment_status
                )
                VALUES (?, ?, ?, ?, ?, ?, 'Pending')
            """, (
                employee_id,
                salary_month,
                basic_salary,
                allowances,
                deductions,
                net_salary
            ))

            connection.commit()

            return cursor.lastrowid

    # ------------------------------------------
    # GET ALL PAYROLL RECORDS
    # ------------------------------------------

    def get_all_payroll(self):

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                SELECT
                    p.payroll_id,
                    p.employee_id,
                    e.first_name,
                    e.last_name,
                    e.job_title,
                    d.department_name,
                    p.salary_month,
                    p.basic_salary,
                    p.allowances,
                    p.deductions,
                    p.net_salary,
                    p.payment_status
                FROM payroll p

                JOIN employees e
                    ON p.employee_id = e.employee_id

                LEFT JOIN departments d
                    ON e.department_id = d.department_id

                ORDER BY p.salary_month DESC, p.payroll_id DESC
            """)

            return cursor.fetchall()

    # ------------------------------------------
    # UPDATE PAYMENT STATUS
    # ------------------------------------------

    def update_payment_status(self, payroll_id, status):

        if status not in ["Pending", "Paid"]:
            raise ValueError("Invalid payment status.")

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                UPDATE payroll
                SET payment_status = ?
                WHERE payroll_id = ?
                AND payment_status = 'Pending'
            """, (
                status,
                payroll_id
            ))

            connection.commit()

            return cursor.rowcount > 0

    # ------------------------------------------
    # GET PAYROLL SUMMARY
    # ------------------------------------------

    def get_payroll_summary(self):

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN payment_status = 'Paid' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN payment_status = 'Pending' THEN 1 ELSE 0 END),
                    SUM(net_salary)
                FROM payroll
            """)

            result = cursor.fetchone()

            return tuple(value or 0 for value in result)

    # ------------------------------------------
    # GET EMPLOYEE PAYROLL HISTORY
    # ------------------------------------------

    def get_employee_payroll(self, employee_id):

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                SELECT
                    payroll_id,
                    salary_month,
                    basic_salary,
                    allowances,
                    deductions,
                    net_salary,
                    payment_status
                FROM payroll
                WHERE employee_id = ?
                ORDER BY salary_month DESC
            """, (employee_id,))

            return cursor.fetchall()
