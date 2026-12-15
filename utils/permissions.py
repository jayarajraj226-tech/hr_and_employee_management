from contextlib import closing
from database import get_connection

ALL_ROLES = ("Admin", "HR", "Manager", "Team Leader", "Employee")
PRIVILEGED_ROLES = ("Admin", "HR", "Manager", "Team Leader")


def is_admin(user):
    return bool(user and user.get("role") == "Admin")


def is_hr_or_admin(user):
    return bool(user and user.get("role") in ("Admin", "HR"))


def is_manager_or_above(user):
    return bool(user and user.get("role") in ("Admin", "HR", "Manager"))


def is_tl_or_above(user):
    return bool(user and user.get("role") in ("Admin", "HR", "Manager", "Team Leader"))


def get_authorized_employee_ids(user):
    """Return list of employee_ids the user is authorized to manage/view, or None for all."""
    if not user:
        return []

    role = user.get("role")
    if role in ("Admin", "HR"):
        return None  # Unrestricted company-wide access

    if role == "Employee":
        emp_id = user.get("employee_id")
        return [emp_id] if emp_id is not None else []

    user_id = user.get("user_id")
    dept_id = user.get("department_id")
    team_id = user.get("team_id")

    with closing(get_connection()) as connection:
        cursor = connection.cursor()

        if role == "Manager":
            cursor.execute(
                """
                SELECT DISTINCT e.employee_id
                FROM employees e
                LEFT JOIN teams t ON e.team_id = t.team_id
                WHERE e.employment_status = 'Active'
                  AND (
                      e.manager_id = ?
                      OR t.manager_id = ?
                      OR (? IS NOT NULL AND e.department_id = ?)
                  )
                ORDER BY e.employee_id
                """,
                (user_id, user_id, dept_id, dept_id),
            )
            return [row[0] for row in cursor.fetchall()]

        if role == "Team Leader":
            cursor.execute(
                """
                SELECT DISTINCT e.employee_id
                FROM employees e
                LEFT JOIN teams t ON e.team_id = t.team_id
                WHERE e.employment_status = 'Active'
                  AND (
                      e.team_leader_id = ?
                      OR t.team_leader_id = ?
                      OR (? IS NOT NULL AND e.team_id = ?)
                  )
                ORDER BY e.employee_id
                """,
                (user_id, user_id, team_id, team_id),
            )
            return [row[0] for row in cursor.fetchall()]

    return []


def can_access_employee(user, employee_id):
    """Check whether user has authorization to access a specific employee_id."""
    allowed = get_authorized_employee_ids(user)
    if allowed is None:
        return True
    return employee_id in allowed


def get_user_id_for_employee(employee_id):
    """Return user_id linked to an employee_id, if any."""
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT user_id FROM users WHERE employee_id = ? AND is_active = 1",
            (employee_id,),
        )
        row = cursor.fetchone()
        return row[0] if row else None
