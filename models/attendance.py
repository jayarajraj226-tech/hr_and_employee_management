import sqlite3
from contextlib import closing
from datetime import date, datetime
from zoneinfo import ZoneInfo

from database import get_connection
from models.audit import AuditLog
from models.notification import Notification
from models.settings import SystemSettings


class Attendance:

    def _company_now(self):
        tz_name = SystemSettings.get_setting("company_timezone", "Asia/Kolkata")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("Asia/Kolkata")
        return datetime.now(tz)

    def _policy(self):
        req_hours = float(SystemSettings.get_setting("required_daily_hours", "8.0") or 8.0)
        break_mins = int(float(SystemSettings.get_setting("break_minutes", "0") or 0))
        late_cutoff = SystemSettings.get_setting("late_cutoff_time", "09:15") or "09:15"
        return req_hours, break_mins, late_cutoff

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

    def get_today_record(self, employee_id):
        today_str = self._company_now().strftime("%Y-%m-%d")
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT attendance_id, attendance_date, check_in, check_out, status,
                       total_hours, required_hours, shortfall_hours, work_status, break_minutes
                FROM attendance
                WHERE employee_id = ? AND attendance_date = ?
                """,
                (employee_id, today_str),
            )
            return cursor.fetchone()

    def check_in(self, employee_id, actor_user_id=None):
        now = self._company_now()
        attendance_date = now.strftime("%Y-%m-%d")
        check_in_time = now.strftime("%H:%M:%S")
        req_hours, break_mins, late_cutoff = self._policy()

        status = "Late" if now.strftime("%H:%M") > late_cutoff else "Present"

        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO attendance (
                    employee_id, attendance_date, check_in, status,
                    required_hours, break_minutes, work_status
                )
                VALUES (?, ?, ?, ?, ?, ?, 'Incomplete Attendance')
                """,
                (
                    employee_id,
                    attendance_date,
                    check_in_time,
                    status,
                    req_hours,
                    break_mins,
                ),
            )
            connection.commit()

        AuditLog.log(
            actor_user_id,
            "CHECK_IN",
            "attendance",
            employee_id,
            f"Checked in at {check_in_time} ({status})",
        )
        return status

    def check_out(self, employee_id, actor_user_id=None):
        now = self._company_now()
        attendance_date = now.strftime("%Y-%m-%d")
        check_out_time = now.strftime("%H:%M:%S")

        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT attendance_id, check_in, required_hours, break_minutes
                FROM attendance
                WHERE employee_id = ?
                  AND attendance_date = ?
                  AND check_in IS NOT NULL
                  AND check_out IS NULL
                """,
                (employee_id, attendance_date),
            )
            row = cursor.fetchone()
            if not row:
                return None

            att_id, check_in_str, req_hours, break_mins = row
            req_hours = float(req_hours or 8.0)
            break_mins = int(break_mins or 0)

            in_dt = datetime.strptime(f"{attendance_date} {check_in_str}", "%Y-%m-%d %H:%M:%S")
            out_dt = datetime.strptime(f"{attendance_date} {check_out_time}", "%Y-%m-%d %H:%M:%S")
            elapsed_hours = max(0.0, (out_dt - in_dt).total_seconds() / 3600.0)
            total_hours = max(0.0, round(elapsed_hours - (break_mins / 60.0), 2))
            shortfall = max(0.0, round(req_hours - total_hours, 2))
            work_status = "Completed" if total_hours >= req_hours else "Shortfall"

            cursor.execute(
                """
                UPDATE attendance
                SET check_out = ?,
                    total_hours = ?,
                    shortfall_hours = ?,
                    work_status = ?
                WHERE attendance_id = ?
                """,
                (check_out_time, total_hours, shortfall, work_status, att_id),
            )
            connection.commit()

        if work_status == "Shortfall":
            Notification.notify_roles(
                ["HR"],
                "Attendance Shortfall Alert",
                f"EMP{employee_id:04d} worked {total_hours:.2f}h on {attendance_date} "
                f"(Shortfall: {shortfall:.2f}h).",
                notification_type="warning",
                related_record_id=att_id,
            )

        AuditLog.log(
            actor_user_id,
            "CHECK_OUT",
            "attendance",
            att_id,
            f"Checked out at {check_out_time} ({total_hours:.2f}h, {work_status})",
        )
        return {
            "check_out": check_out_time,
            "total_hours": total_hours,
            "required_hours": req_hours,
            "shortfall_hours": shortfall,
            "work_status": work_status,
        }

    def mark_absent(self, employee_id, attendance_date, actor_user_id=None):
        req_hours, _, _ = self._policy()
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO attendance (
                    employee_id, attendance_date, status,
                    total_hours, required_hours, shortfall_hours, work_status
                )
                VALUES (?, ?, 'Absent', 0.0, ?, ?, 'Absent')
                """,
                (employee_id, attendance_date, req_hours, req_hours),
            )
            connection.commit()
        AuditLog.log(
            actor_user_id,
            "MARK_ABSENT",
            "attendance",
            employee_id,
            f"Marked absent on {attendance_date}",
        )

    def get_attendance_records(
        self,
        start_date=None,
        end_date=None,
        employee_id=None,
        department_id=None,
        employee_ids=None,
        only_shortfall=False,
        only_incomplete=False,
    ):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            query = """
                SELECT
                    a.attendance_id,
                    a.employee_id,
                    e.first_name,
                    e.last_name,
                    COALESCE(d.department_name, 'Unassigned'),
                    a.attendance_date,
                    a.check_in,
                    a.check_out,
                    a.status,
                    a.total_hours,
                    COALESCE(a.required_hours, 8.0),
                    a.shortfall_hours,
                    COALESCE(
                        a.work_status,
                        CASE
                            WHEN a.status = 'Absent' THEN 'Absent'
                            WHEN a.check_in IS NOT NULL AND a.check_out IS NULL THEN 'Incomplete Attendance'
                            WHEN a.check_in IS NULL THEN 'Not Checked In'
                            ELSE 'Completed'
                        END
                    ),
                    COALESCE(a.break_minutes, 0)
                FROM attendance a
                JOIN employees e ON a.employee_id = e.employee_id
                LEFT JOIN departments d ON e.department_id = d.department_id
                WHERE 1=1
            """
            params = []

            if start_date:
                query += " AND a.attendance_date >= ?"
                params.append(start_date)
            if end_date:
                query += " AND a.attendance_date <= ?"
                params.append(end_date)
            if employee_id:
                query += " AND a.employee_id = ?"
                params.append(employee_id)
            if department_id:
                query += " AND e.department_id = ?"
                params.append(department_id)
            if employee_ids is not None:
                if not employee_ids:
                    return []
                placeholders = ",".join("?" for _ in employee_ids)
                query += f" AND a.employee_id IN ({placeholders})"
                params.extend(employee_ids)
            if only_shortfall:
                query += " AND a.work_status = 'Shortfall'"
            if only_incomplete:
                query += " AND a.check_in IS NOT NULL AND a.check_out IS NULL"

            query += " ORDER BY a.attendance_date DESC, a.attendance_id DESC"
            cursor.execute(query, params)
            return cursor.fetchall()

    def get_attendance_summary(self, attendance_date=None, employee_ids=None):
        if attendance_date is None:
            attendance_date = self._company_now().strftime("%Y-%m-%d")

        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            where = "WHERE attendance_date = ?"
            params = [attendance_date]
            if employee_ids is not None:
                if not employee_ids:
                    return (0, 0, 0, 0, 0, 0)
                placeholders = ",".join("?" for _ in employee_ids)
                where += f" AND employee_id IN ({placeholders})"
                params.extend(employee_ids)

            cursor.execute(
                f"""
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Late' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Absent' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN work_status = 'Shortfall' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN check_in IS NOT NULL AND check_out IS NULL THEN 1 ELSE 0 END)
                FROM attendance
                {where}
                """,
                tuple(params),
            )
            result = cursor.fetchone()
            return tuple(value or 0 for value in result)
