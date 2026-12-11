
from database import get_connection


class Reports:

    def _fetchall(self, query, params=()):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor.fetchall()
        finally:
            conn.close()

    def get_employee_summary(self):
        return self._fetchall("""
            SELECT
                COUNT(*),
                SUM(CASE WHEN employment_status = 'Active' THEN 1 ELSE 0 END),
                SUM(CASE WHEN employment_status = 'Inactive' THEN 1 ELSE 0 END)
            FROM employees
        """)[0]

    def get_department_headcount(self):
        return self._fetchall("""
            SELECT
                COALESCE(d.department_name, 'Unassigned'),
                COUNT(e.employee_id)
            FROM employees e
            LEFT JOIN departments d
                ON e.department_id = d.department_id
            GROUP BY d.department_name
            ORDER BY COUNT(e.employee_id) DESC
        """)

    def get_attendance_summary(self):
        return self._fetchall("""
            SELECT status, COUNT(*)
            FROM attendance
            GROUP BY status
            ORDER BY status
        """)

    def get_monthly_attendance(self):
        return self._fetchall("""
            SELECT
                strftime('%Y-%m', attendance_date) AS month,
                SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'Late' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END)
            FROM attendance
            GROUP BY month
            ORDER BY month
        """)

    def get_leave_summary(self):
        return self._fetchall("""
            SELECT status, COUNT(*)
            FROM leaves
            GROUP BY status
            ORDER BY status
        """)

    def get_monthly_payroll(self):
        return self._fetchall("""
            SELECT
                strftime('%Y-%m', salary_month) AS month,
                SUM(net_salary)
            FROM payroll
            GROUP BY month
            ORDER BY month
        """)

    def get_performance_distribution(self):
        return self._fetchall("""
            SELECT rating, COUNT(*)
            FROM performance
            GROUP BY rating
            ORDER BY rating
        """)

    def get_payroll_totals(self):
        return self._fetchall("""
            SELECT
                COALESCE(SUM(net_salary), 0),
                COALESCE(SUM(
                    CASE WHEN payment_status = 'Paid'
                    THEN net_salary ELSE 0 END
                ), 0),
                COALESCE(SUM(
                    CASE WHEN payment_status = 'Pending'
                    THEN net_salary ELSE 0 END
                ), 0)
            FROM payroll
        """)[0]
