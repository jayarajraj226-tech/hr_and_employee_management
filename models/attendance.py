
import sqlite3
from datetime import date, datetime
from contextlib import closing

from database import get_connection


class Attendance:

    LATE_TIME = "09:15"

    # ------------------------------------------
    # GET EMPLOYEES
    # ------------------------------------------

    def get_employees(self):

        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                SELECT employee_id, first_name, last_name
                FROM employees
                WHERE employment_status = 'Active'
                ORDER BY first_name
            """)

            return cursor.fetchall()

    # ------------------------------------------
    # EMPLOYEE CHECK-IN
    # ------------------------------------------

    def check_in(self, employee_id):

        current_datetime = datetime.now()

        attendance_date = current_datetime.strftime("%Y-%m-%d")
        check_in_time = current_datetime.strftime("%H:%M:%S")

        late_time = current_datetime.strftime("%H:%M")

        status = (
            "Late"
            if late_time > self.LATE_TIME
            else "Present"
        )

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO attendance (
                    employee_id,
                    attendance_date,
                    check_in,
                    status
                )
                VALUES (?, ?, ?, ?)
            """, (
                employee_id,
                attendance_date,
                check_in_time,
                status
            ))

            connection.commit()

        return status

    # ------------------------------------------
    # EMPLOYEE CHECK-OUT
    # ------------------------------------------

    def check_out(self, employee_id):

        current_datetime = datetime.now()

        attendance_date = current_datetime.strftime("%Y-%m-%d")
        check_out_time = current_datetime.strftime("%H:%M:%S")

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                UPDATE attendance
                SET check_out = ?
                WHERE employee_id = ?
                AND attendance_date = ?
                AND check_in IS NOT NULL
                AND check_out IS NULL
            """, (
                check_out_time,
                employee_id,
                attendance_date
            ))

            connection.commit()

            return cursor.rowcount > 0

    # ------------------------------------------
    # MARK EMPLOYEE ABSENT
    # ------------------------------------------

    def mark_absent(self, employee_id, attendance_date):

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO attendance (
                    employee_id,
                    attendance_date,
                    status
                )
                VALUES (?, ?, 'Absent')
            """, (
                employee_id,
                attendance_date
            ))

            connection.commit()

    # ------------------------------------------
    # GET ATTENDANCE RECORDS
    # ------------------------------------------

    def get_attendance_records(
        self,
        start_date=None,
        end_date=None,
        employee_id=None
    ):

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            query = """
                SELECT
                    a.attendance_id,
                    a.employee_id,
                    e.first_name,
                    e.last_name,
                    d.department_name,
                    a.attendance_date,
                    a.check_in,
                    a.check_out,
                    a.status
                FROM attendance a

                JOIN employees e
                    ON a.employee_id = e.employee_id

                LEFT JOIN departments d
                    ON e.department_id = d.department_id

                WHERE 1=1
            """

            parameters = []

            if start_date:
                query += " AND a.attendance_date >= ?"
                parameters.append(start_date)

            if end_date:
                query += " AND a.attendance_date <= ?"
                parameters.append(end_date)

            if employee_id:
                query += " AND a.employee_id = ?"
                parameters.append(employee_id)

            query += " ORDER BY a.attendance_date DESC, a.attendance_id DESC"

            cursor.execute(query, parameters)

            return cursor.fetchall()

    # ------------------------------------------
    # GET ATTENDANCE SUMMARY
    # ------------------------------------------

    def get_attendance_summary(self, attendance_date=None):

        if attendance_date is None:
            attendance_date = date.today().isoformat()

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Late' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END)
                FROM attendance
                WHERE attendance_date = ?
            """, (attendance_date,))

            result = cursor.fetchone()

            return tuple(value or 0 for value in result)
