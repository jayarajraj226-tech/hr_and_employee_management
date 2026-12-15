from contextlib import closing
from datetime import date

from database import get_connection
from models.audit import AuditLog
from models.notification import Notification
from models.settings import SystemSettings
from utils.permissions import get_user_id_for_employee


class Leave:

    LEAVE_TYPES = [
        "Casual Leave",
        "Sick Leave",
        "Annual Leave",
        "Emergency Leave",
        "Personal Leave",
    ]

    def get_leave_types(self):
        custom_raw = SystemSettings.get_setting("custom_leave_types", "") or ""
        custom = [t.strip() for t in custom_raw.split(",") if t.strip()]
        seen = set(self.LEAVE_TYPES)
        return self.LEAVE_TYPES + [t for t in custom if t not in seen]

    def get_leave_balances(self, employee_id):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT COALESCE(annual_leave_balance, 12),
                       COALESCE(sick_leave_balance, 6),
                       COALESCE(casual_leave_balance, 6)
                FROM employees
                WHERE employee_id = ?
                """,
                (employee_id,),
            )
            row = cursor.fetchone()
            return tuple(float(v) for v in row) if row else (12.0, 6.0, 6.0)

    def get_employees(self, employee_ids=None):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            if employee_ids is None:
                cursor.execute("""
                    SELECT employee_id, first_name, last_name
                    FROM employees
                    WHERE employment_status = 'Active'
                    ORDER BY first_name
                """)
            elif not employee_ids:
                return []
            else:
                placeholders = ",".join("?" for _ in employee_ids)
                cursor.execute(
                    f"""
                    SELECT employee_id, first_name, last_name
                    FROM employees
                    WHERE employment_status = 'Active'
                      AND employee_id IN ({placeholders})
                    ORDER BY first_name
                    """,
                    tuple(employee_ids),
                )
            return cursor.fetchall()

    def apply_leave(
        self,
        employee_id,
        leave_type,
        start_date,
        end_date,
        reason,
        attachment_name=None,
        attachment_data=None,
        actor_user_id=None,
    ):
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)

        if start > end:
            raise ValueError("End date cannot be before start date.")
        if start < date.today():
            raise ValueError("Leave cannot start in the past.")
        if leave_type not in self.get_leave_types():
            raise ValueError("Invalid leave type.")
        if not reason.strip():
            raise ValueError("Leave reason is required.")

        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT employee_id, first_name || ' ' || last_name, manager_id, team_leader_id
                FROM employees
                WHERE employee_id = ? AND employment_status = 'Active'
                """,
                (employee_id,),
            )
            employee = cursor.fetchone()
            if employee is None:
                raise ValueError("Active employee not found.")

            _, emp_name, mgr_id, tl_id = employee

            cursor.execute(
                """
                SELECT leave_id FROM leaves
                WHERE employee_id = ?
                  AND status IN ('Pending', 'Approved')
                  AND NOT (end_date < ? OR start_date > ?)
                """,
                (employee_id, start_date, end_date),
            )
            if cursor.fetchone():
                raise ValueError("Employee already has an overlapping pending or approved leave.")

            cursor.execute(
                """
                INSERT INTO leaves (
                    employee_id, leave_type, start_date, end_date,
                    reason, status, attachment_name, attachment_data
                )
                VALUES (?, ?, ?, ?, ?, 'Pending', ?, ?)
                """,
                (
                    employee_id,
                    leave_type,
                    start_date,
                    end_date,
                    reason.strip(),
                    attachment_name,
                    attachment_data,
                ),
            )
            leave_id = cursor.lastrowid
            connection.commit()

        Notification.notify_roles(
            ["HR"],
            "New Leave Request",
            f"{emp_name} requested {leave_type} ({start_date} to {end_date}).",
            notification_type="leave",
            related_record_id=leave_id,
        )
        for lead_uid in (mgr_id, tl_id):
            if lead_uid:
                Notification.create(
                    lead_uid,
                    "Team Leave Request",
                    f"{emp_name} requested {leave_type} ({start_date} to {end_date}).",
                    notification_type="leave",
                    related_record_id=leave_id,
                )
        AuditLog.log(
            actor_user_id or get_user_id_for_employee(employee_id),
            "APPLY_LEAVE",
            "leave",
            leave_id,
            f"EMP{employee_id:04d} requested {leave_type} ({start_date}..{end_date})",
        )
        return leave_id

    def get_all_leaves(self, employee_ids=None):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            base = """
                SELECT
                    l.leave_id, l.employee_id, e.first_name, e.last_name,
                    l.leave_type, l.start_date, l.end_date, l.reason,
                    l.status, l.applied_at, l.attachment_name, l.decision_note
                FROM leaves l
                JOIN employees e ON l.employee_id = e.employee_id
            """
            if employee_ids is None:
                cursor.execute(base + " ORDER BY l.applied_at DESC")
            elif not employee_ids:
                return []
            else:
                placeholders = ",".join("?" for _ in employee_ids)
                cursor.execute(
                    base + f" WHERE l.employee_id IN ({placeholders}) ORDER BY l.applied_at DESC",
                    tuple(employee_ids),
                )
            return cursor.fetchall()

    def get_pending_leaves(self, employee_ids=None):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            base = """
                SELECT
                    l.leave_id, l.employee_id, e.first_name, e.last_name,
                    l.leave_type, l.start_date, l.end_date, l.reason, l.status
                FROM leaves l
                JOIN employees e ON l.employee_id = e.employee_id
                WHERE l.status = 'Pending'
            """
            if employee_ids is None:
                cursor.execute(base + " ORDER BY l.applied_at ASC")
            elif not employee_ids:
                return []
            else:
                placeholders = ",".join("?" for _ in employee_ids)
                cursor.execute(
                    base + f" AND l.employee_id IN ({placeholders}) ORDER BY l.applied_at ASC",
                    tuple(employee_ids),
                )
            return cursor.fetchall()

    def update_leave_status(self, leave_id, status, approver_id=None, approver_role=None, decision_note=""):
        if status not in ["Approved", "Rejected"]:
            raise ValueError("Invalid leave status.")

        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT employee_id, leave_type, start_date, end_date
                FROM leaves
                WHERE leave_id = ? AND status = 'Pending'
                """,
                (leave_id,),
            )
            leave_row = cursor.fetchone()
            if not leave_row:
                return False

            emp_id, leave_type, start_dt, end_dt = leave_row
            days = self.calculate_leave_days(start_dt, end_dt)

            cursor.execute(
                """
                UPDATE leaves
                SET status = ?, approved_by = ?, approver_role = ?,
                    decision_note = ?, updated_at = CURRENT_TIMESTAMP
                WHERE leave_id = ? AND status = 'Pending'
                """,
                (status, approver_id, approver_role, (decision_note or "").strip(), leave_id),
            )
            if cursor.rowcount == 0:
                return False

            # Deduct leave balance only upon approval
            if status == "Approved":
                col_map = {
                    "Annual Leave": "annual_leave_balance",
                    "Sick Leave": "sick_leave_balance",
                    "Casual Leave": "casual_leave_balance",
                }
                bal_col = col_map.get(leave_type)
                if bal_col:
                    cursor.execute(
                        f"UPDATE employees SET {bal_col} = MAX(0, COALESCE({bal_col}, 0) - ?) WHERE employee_id = ?",
                        (days, emp_id),
                    )

            connection.commit()

        emp_uid = get_user_id_for_employee(emp_id)
        if emp_uid:
            Notification.create(
                emp_uid,
                f"Leave Request {status}",
                f"LEAVE{leave_id:04d} ({leave_type}: {start_dt} to {end_dt}) was {status}.",
                notification_type="leave",
                related_record_id=leave_id,
            )
        AuditLog.log(
            approver_id,
            f"LEAVE_{status.upper()}",
            "leave",
            leave_id,
            f"EMP{emp_id:04d} {leave_type} ({days}d) -> {status}",
        )
        return True

    def get_leave_summary(self, employee_ids=None):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            where = ""
            params = ()
            if employee_ids is not None:
                if not employee_ids:
                    return (0, 0, 0, 0)
                placeholders = ",".join("?" for _ in employee_ids)
                where = f" WHERE employee_id IN ({placeholders})"
                params = tuple(employee_ids)

            cursor.execute(
                f"""
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Approved' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Rejected' THEN 1 ELSE 0 END)
                FROM leaves
                {where}
                """,
                params,
            )
            result = cursor.fetchone()
            return tuple(value or 0 for value in result)

    def get_employee_leaves(self, employee_id):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute("""
                SELECT
                    l.leave_id, l.employee_id, e.first_name, e.last_name,
                    l.leave_type, l.start_date, l.end_date, l.reason,
                    l.status, l.applied_at, l.decision_note
                FROM leaves l
                JOIN employees e ON l.employee_id = e.employee_id
                WHERE l.employee_id = ?
                ORDER BY l.applied_at DESC
            """, (employee_id,))
            return cursor.fetchall()

    def get_employee_leave_summary(self, employee_id):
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

    def calculate_leave_days(self, start_date, end_date):
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        return (end - start).days + 1
