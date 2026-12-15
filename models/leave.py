
from datetime import date
from contextlib import closing

from database import get_connection


class Leave:

    LEAVE_TYPES = [
        "Casual Leave",
        "Sick Leave",
        "Annual Leave",
        "Emergency Leave",
        "Personal Leave"
    ]

    # ------------------------------------------
    # GET ACTIVE EMPLOYEES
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
    # APPLY FOR LEAVE
    # ------------------------------------------

    def apply_leave(
        self,
        employee_id,
        leave_type,
        start_date,
        end_date,
        reason
    ):

        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)

        if start > end:
            raise ValueError("End date cannot be before start date.")

        if start < date.today():
            raise ValueError("Leave cannot start in the past.")

        if leave_type not in self.LEAVE_TYPES:
            raise ValueError("Invalid leave type.")

        if not reason.strip():
            raise ValueError("Leave reason is required.")

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            # Verify employee exists and is active
            cursor.execute("""
                SELECT employee_id
                FROM employees
                WHERE employee_id = ?
                AND employment_status = 'Active'
            """, (employee_id,))

            employee = cursor.fetchone()

            if employee is None:
                raise ValueError("Active employee not found.")

            # Check overlapping pending or approved leaves
            cursor.execute("""
                SELECT leave_id
                FROM leaves
                WHERE employee_id = ?
                AND status IN ('Pending', 'Approved')
                AND NOT (
                    end_date < ?
                    OR start_date > ?
                )
            """, (
                employee_id,
                start_date,
                end_date
            ))

            existing_leave = cursor.fetchone()

            if existing_leave:
                raise ValueError(
                    "Employee already has an overlapping "
                    "pending or approved leave."
                )

            cursor.execute("""
                INSERT INTO leaves (
                    employee_id,
                    leave_type,
                    start_date,
                    end_date,
                    reason,
                    status
                )
                VALUES (?, ?, ?, ?, ?, 'Pending')
            """, (
                employee_id,
                leave_type,
                start_date,
                end_date,
                reason.strip()
            ))

            connection.commit()

            return cursor.lastrowid

    # ------------------------------------------
    # GET ALL LEAVE RECORDS
    # ------------------------------------------

    def get_all_leaves(self):

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                SELECT
                    l.leave_id,
                    l.employee_id,
                    e.first_name,
                    e.last_name,
                    l.leave_type,
                    l.start_date,
                    l.end_date,
                    l.reason,
                    l.status,
                    l.applied_at
                FROM leaves l

                JOIN employees e
                    ON l.employee_id = e.employee_id

                ORDER BY l.applied_at DESC
            """)

            return cursor.fetchall()

    # ------------------------------------------
    # GET PENDING LEAVE REQUESTS
    # ------------------------------------------

    def get_pending_leaves(self):

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                SELECT
                    l.leave_id,
                    l.employee_id,
                    e.first_name,
                    e.last_name,
                    l.leave_type,
                    l.start_date,
                    l.end_date,
                    l.reason,
                    l.status
                FROM leaves l

                JOIN employees e
                    ON l.employee_id = e.employee_id

                WHERE l.status = 'Pending'

                ORDER BY l.applied_at ASC
            """)

            return cursor.fetchall()

    # ------------------------------------------
    # APPROVE OR REJECT LEAVE
    # ------------------------------------------

    def update_leave_status(self, leave_id, status):

        if status not in ["Approved", "Rejected"]:
            raise ValueError("Invalid leave status.")

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                UPDATE leaves
                SET status = ?
                WHERE leave_id = ?
                AND status = 'Pending'
            """, (
                status,
                leave_id
            ))

            connection.commit()

            return cursor.rowcount > 0

    # ------------------------------------------
    # GET LEAVE SUMMARY
    # ------------------------------------------

    def get_leave_summary(self):

        with closing(get_connection()) as connection:

            cursor = connection.cursor()

            cursor.execute("""
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Approved' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Rejected' THEN 1 ELSE 0 END)
                FROM leaves
            """)

            result = cursor.fetchone()

            return tuple(value or 0 for value in result)

    def get_employee_leaves(self, employee_id):
        """Return leave records for a specific employee ordered by newest first."""
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute("""
                SELECT
                    l.leave_id,
                    l.employee_id,
                    e.first_name,
                    e.last_name,
                    l.leave_type,
                    l.start_date,
                    l.end_date,
                    l.reason,
                    l.status,
                    l.applied_at
                FROM leaves l
                JOIN employees e
                    ON l.employee_id = e.employee_id
                WHERE l.employee_id = ?
                ORDER BY l.applied_at DESC
            """, (employee_id,))
            return cursor.fetchall()

    def get_employee_leave_summary(self, employee_id):
        """Return (total, pending, approved, rejected) leave counts for one employee."""
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute("""
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Approved' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Rejected' THEN 1 ELSE 0 END)
                FROM leaves
                WHERE employee_id = ?
            """, (employee_id,))
            result = cursor.fetchone()
            return tuple(value or 0 for value in result)

    def get_employee_contact(self, employee_id):
        """Return (email, full_name) for an employee_id."""
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT email, first_name || ' ' || last_name
                FROM employees
                WHERE employee_id = ?
                """,
                (employee_id,),
            )
            return cursor.fetchone()

    # ------------------------------------------
    # CALCULATE LEAVE DAYS
    # ------------------------------------------

    def calculate_leave_days(self, start_date, end_date):

        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)

        if start > end:
            return 0

        # Inclusive calendar days, including weekends
        return (end - start).days + 1
