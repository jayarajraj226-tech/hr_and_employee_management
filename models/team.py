from contextlib import closing
import sqlite3
from database import get_connection


class Team:
    """Manage company teams, department links, Manager/TL assignments, and members."""

    def create_team(self, team_name, department_id=None, manager_id=None, team_leader_id=None, description=""):
        team_name = team_name.strip()
        if not team_name:
            raise ValueError("Team name is required.")

        try:
            with closing(get_connection()) as connection:
                cursor = connection.cursor()
                cursor.execute(
                    """
                    INSERT INTO teams (team_name, department_id, manager_id, team_leader_id, description)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (team_name, department_id, manager_id, team_leader_id, description.strip()),
                )
                team_id = cursor.lastrowid
                connection.commit()
                return team_id
        except sqlite3.IntegrityError:
            raise ValueError("A team with this name already exists.")

    def get_all_teams(self):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT
                    t.team_id,
                    t.team_name,
                    t.department_id,
                    COALESCE(d.department_name, 'Unassigned'),
                    t.manager_id,
                    COALESCE(m.full_name, m.username, 'Unassigned'),
                    t.team_leader_id,
                    COALESCE(tl.full_name, tl.username, 'Unassigned'),
                    t.description,
                    (SELECT COUNT(*) FROM employees e WHERE e.team_id = t.team_id AND e.employment_status = 'Active')
                FROM teams t
                LEFT JOIN departments d ON t.department_id = d.department_id
                LEFT JOIN users m ON t.manager_id = m.user_id
                LEFT JOIN users tl ON t.team_leader_id = tl.user_id
                ORDER BY t.team_name
                """
            )
            return cursor.fetchall()

    def update_team(self, team_id, team_name, department_id=None, manager_id=None, team_leader_id=None, description=""):
        team_name = team_name.strip()
        if not team_name:
            raise ValueError("Team name is required.")
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                UPDATE teams
                SET team_name = ?, department_id = ?, manager_id = ?,
                    team_leader_id = ?, description = ?
                WHERE team_id = ?
                """,
                (team_name, department_id, manager_id, team_leader_id, description.strip(), team_id),
            )
            connection.commit()
            return cursor.rowcount > 0

    def assign_employee(self, employee_id, team_id):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            if team_id is None:
                cursor.execute(
                    "UPDATE employees SET team_id = NULL, manager_id = NULL, team_leader_id = NULL WHERE employee_id = ?",
                    (employee_id,),
                )
            else:
                cursor.execute(
                    "SELECT department_id, manager_id, team_leader_id FROM teams WHERE team_id = ?",
                    (team_id,),
                )
                team_row = cursor.fetchone()
                if not team_row:
                    raise ValueError("Team not found.")
                dept_id, mgr_id, tl_id = team_row
                cursor.execute(
                    """
                    UPDATE employees
                    SET team_id = ?,
                        department_id = COALESCE(?, department_id),
                        manager_id = ?,
                        team_leader_id = ?
                    WHERE employee_id = ?
                    """,
                    (team_id, dept_id, mgr_id, tl_id, employee_id),
                )
            connection.commit()
            return cursor.rowcount > 0

    def delete_team(self, team_id):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute("UPDATE employees SET team_id = NULL WHERE team_id = ?", (team_id,))
            cursor.execute("DELETE FROM teams WHERE team_id = ?", (team_id,))
            connection.commit()
            return cursor.rowcount > 0
