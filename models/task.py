from contextlib import closing
from datetime import date, datetime
from zoneinfo import ZoneInfo

from database import get_connection
from models.audit import AuditLog
from models.notification import Notification
from utils.permissions import get_user_id_for_employee


class Task:
    """Task assignment, tracking, comments, and overdue detection."""

    PRIORITIES = ["Low", "Medium", "High", "Critical"]
    STATUSES = ["Assigned", "In Progress", "On Hold", "Completed", "Overdue"]

    def _today_ist(self):
        return datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()

    def refresh_overdue_tasks(self):
        """Mark past-deadline non-completed tasks as Overdue and send one-time alerts."""
        today_str = self._today_ist()
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            newly_overdue = cursor.execute(
                """
                SELECT task_id, task_title, assigned_to, assigned_by, deadline
                FROM tasks
                WHERE deadline < ?
                  AND status IN ('Assigned', 'In Progress', 'On Hold')
                """,
                (today_str,),
            ).fetchall()

            if newly_overdue:
                cursor.execute(
                    """
                    UPDATE tasks
                    SET status = 'Overdue', updated_at = CURRENT_TIMESTAMP
                    WHERE deadline < ?
                      AND status IN ('Assigned', 'In Progress', 'On Hold')
                    """,
                    (today_str,),
                )
            connection.commit()

        for tid, title, emp_id, lead_uid, dl in newly_overdue:
            emp_uid = get_user_id_for_employee(emp_id)
            if emp_uid:
                Notification.create(
                    emp_uid,
                    "Task Overdue",
                    f"TASK{tid:04d}: {title} passed its deadline ({dl}).",
                    notification_type="warning",
                    related_record_id=tid,
                )
            if lead_uid:
                Notification.create(
                    lead_uid,
                    "Team Task Overdue",
                    f"TASK{tid:04d} ({title}) is now overdue (deadline {dl}).",
                    notification_type="warning",
                    related_record_id=tid,
                )

    def create_task(
        self,
        task_title,
        task_description,
        assigned_by,
        assigned_by_role,
        assigned_to,
        deadline,
        priority="Medium",
        instructions="",
        assigned_date=None,
        team_id=None,
    ):
        task_title = task_title.strip()
        if not task_title:
            raise ValueError("Task title is required.")
        if priority not in self.PRIORITIES:
            raise ValueError("Invalid task priority.")

        assigned_dt = assigned_date or self._today_ist()
        if deadline < assigned_dt:
            raise ValueError("Deadline cannot be before assigned date.")

        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO tasks (
                    task_title, task_description, instructions,
                    assigned_by, assigned_by_role, assigned_to, team_id,
                    assigned_date, deadline, priority, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Assigned')
                """,
                (
                    task_title,
                    (task_description or "").strip(),
                    (instructions or "").strip(),
                    assigned_by,
                    assigned_by_role,
                    assigned_to,
                    team_id,
                    assigned_dt,
                    deadline,
                    priority,
                ),
            )
            task_id = cursor.lastrowid
            cursor.execute(
                """
                INSERT INTO task_updates (task_id, user_id, comment, old_status, new_status)
                VALUES (?, ?, ?, NULL, 'Assigned')
                """,
                (task_id, assigned_by, "Task assigned"),
            )
            connection.commit()

        emp_uid = get_user_id_for_employee(assigned_to)
        if emp_uid:
            Notification.create(
                emp_uid,
                "New Task Assigned",
                f"TASK{task_id:04d}: {task_title} (Priority: {priority}, Deadline: {deadline})",
                notification_type="task",
                related_record_id=task_id,
            )
        AuditLog.log(
            assigned_by,
            "CREATE_TASK",
            "task",
            task_id,
            f"Assigned '{task_title}' to employee {assigned_to}",
        )
        return task_id

    def get_tasks_for_employee(self, employee_id):
        self.refresh_overdue_tasks()
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT
                    t.task_id, t.task_title, t.task_description, t.instructions,
                    COALESCE(u.full_name, u.username, 'Lead'), t.assigned_by_role,
                    t.assigned_date, t.deadline, t.priority, t.status,
                    t.completion_date, t.completion_notes
                FROM tasks t
                LEFT JOIN users u ON t.assigned_by = u.user_id
                WHERE t.assigned_to = ?
                ORDER BY
                    CASE t.status
                        WHEN 'Overdue' THEN 1
                        WHEN 'In Progress' THEN 2
                        WHEN 'Assigned' THEN 3
                        WHEN 'On Hold' THEN 4
                        ELSE 5
                    END,
                    t.deadline ASC
                """,
                (employee_id,),
            )
            return cursor.fetchall()

    def get_tasks_for_employees(self, employee_ids=None):
        """Return tasks for a list of employee_ids, or all tasks if employee_ids is None."""
        self.refresh_overdue_tasks()
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            base_query = """
                SELECT
                    t.task_id, t.task_title, t.task_description, t.instructions,
                    t.assigned_by, COALESCE(u.full_name, u.username, 'Lead'), t.assigned_by_role,
                    t.assigned_to, e.first_name || ' ' || e.last_name,
                    COALESCE(d.department_name, 'Unassigned'),
                    t.assigned_date, t.deadline, t.priority, t.status,
                    t.completion_date, t.completion_notes
                FROM tasks t
                JOIN employees e ON t.assigned_to = e.employee_id
                LEFT JOIN departments d ON e.department_id = d.department_id
                LEFT JOIN users u ON t.assigned_by = u.user_id
            """
            if employee_ids is None:
                cursor.execute(base_query + " ORDER BY t.task_id DESC")
            elif not employee_ids:
                return []
            else:
                placeholders = ",".join("?" for _ in employee_ids)
                cursor.execute(
                    base_query + f" WHERE t.assigned_to IN ({placeholders}) ORDER BY t.task_id DESC",
                    tuple(employee_ids),
                )
            return cursor.fetchall()

    def update_task_status(self, task_id, user_id, new_status, comment="", completion_notes=None):
        if new_status not in self.STATUSES:
            raise ValueError("Invalid task status.")

        today_str = self._today_ist()
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT status, assigned_by, task_title, assigned_to FROM tasks WHERE task_id = ?",
                (task_id,),
            )
            row = cursor.fetchone()
            if not row:
                raise ValueError("Task not found.")
            old_status, assigned_by, task_title, assigned_to = row

            comp_date = today_str if new_status == "Completed" else None
            cursor.execute(
                """
                UPDATE tasks
                SET status = ?,
                    completion_date = COALESCE(?, completion_date),
                    completion_notes = COALESCE(?, completion_notes),
                    updated_at = CURRENT_TIMESTAMP
                WHERE task_id = ?
                """,
                (new_status, comp_date, completion_notes, task_id),
            )
            cursor.execute(
                """
                INSERT INTO task_updates (task_id, user_id, comment, old_status, new_status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (task_id, user_id, (comment or f"Status updated to {new_status}").strip(), old_status, new_status),
            )
            connection.commit()

        if assigned_by and assigned_by != user_id:
            Notification.create(
                assigned_by,
                f"Task {new_status}",
                f"TASK{task_id:04d} ({task_title}) moved from {old_status} to {new_status}.",
                notification_type="task",
                related_record_id=task_id,
            )
        AuditLog.log(
            user_id,
            "UPDATE_TASK_STATUS",
            "task",
            task_id,
            f"{old_status} -> {new_status}",
        )
        return True

    def edit_or_reassign_task(
        self,
        task_id,
        editor_user_id,
        task_title,
        task_description,
        assigned_to,
        deadline,
        priority,
        instructions="",
    ):
        task_title = task_title.strip()
        if not task_title:
            raise ValueError("Task title is required.")
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute("SELECT status, assigned_to FROM tasks WHERE task_id = ?", (task_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("Task not found.")
            cur_status, old_emp = row
            cursor.execute(
                """
                UPDATE tasks
                SET task_title = ?, task_description = ?, instructions = ?,
                    assigned_to = ?, deadline = ?, priority = ?, updated_at = CURRENT_TIMESTAMP
                WHERE task_id = ?
                """,
                (
                    task_title,
                    (task_description or "").strip(),
                    (instructions or "").strip(),
                    assigned_to,
                    deadline,
                    priority,
                    task_id,
                ),
            )
            cursor.execute(
                """
                INSERT INTO task_updates (task_id, user_id, comment, old_status, new_status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    editor_user_id,
                    f"Task updated (assigned to EMP{assigned_to:04d}, deadline {deadline}, priority {priority})",
                    cur_status,
                    cur_status,
                ),
            )
            connection.commit()

        if old_emp != assigned_to:
            emp_uid = get_user_id_for_employee(assigned_to)
            if emp_uid:
                Notification.create(
                    emp_uid,
                    "Task Reassigned to You",
                    f"TASK{task_id:04d}: {task_title} (Deadline: {deadline})",
                    notification_type="task",
                    related_record_id=task_id,
                )
        AuditLog.log(editor_user_id, "EDIT_TASK", "task", task_id, f"Edited/reassigned TASK{task_id:04d}")
        return True

    def get_task_updates(self, task_id):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT tu.update_id, COALESCE(u.full_name, u.username, 'System'),
                       COALESCE(u.role, '-'), tu.comment, tu.old_status, tu.new_status, tu.created_at
                FROM task_updates tu
                LEFT JOIN users u ON tu.user_id = u.user_id
                WHERE tu.task_id = ?
                ORDER BY tu.update_id DESC
                """,
                (task_id,),
            )
            return cursor.fetchall()

    def get_task_summary(self, employee_ids=None):
        self.refresh_overdue_tasks()
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            where = ""
            params = ()
            if employee_ids is not None:
                if not employee_ids:
                    return (0, 0, 0, 0, 0)
                placeholders = ",".join("?" for _ in employee_ids)
                where = f" WHERE assigned_to IN ({placeholders})"
                params = tuple(employee_ids)

            cursor.execute(
                f"""
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN status = 'Assigned' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'In Progress' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status = 'Overdue' THEN 1 ELSE 0 END)
                FROM tasks
                {where}
                """,
                params,
            )
            row = cursor.fetchone()
            return tuple(v or 0 for v in row)
