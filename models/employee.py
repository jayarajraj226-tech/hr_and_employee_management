
import sqlite3
from contextlib import closing

from database import get_connection


class Employee:

    def add_employee(
        self,
        first_name,
        last_name,
        email,
        phone,
        gender,
        date_of_birth,
        joining_date,
        job_title,
        department_id,
        salary
    ):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO employees (
                    first_name,
                    last_name,
                    email,
                    phone,
                    gender,
                    date_of_birth,
                    joining_date,
                    job_title,
                    department_id,
                    salary
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                first_name,
                last_name,
                email,
                phone,
                gender,
                date_of_birth,
                joining_date,
                job_title,
                department_id,
                salary
            ))

            connection.commit()

            return cursor.lastrowid

    def get_all_employees(self):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                SELECT
                    e.employee_id,
                    e.first_name,
                    e.last_name,
                    e.email,
                    e.phone,
                    e.gender,
                    e.date_of_birth,
                    e.joining_date,
                    e.job_title,
                    d.department_name,
                    e.salary,
                    e.employment_status,
                    e.department_id
                FROM employees e
                LEFT JOIN departments d
                    ON e.department_id = d.department_id
                ORDER BY e.employee_id DESC
            """)

            return cursor.fetchall()

    def get_departments(self):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                SELECT department_id, department_name
                FROM departments
                ORDER BY department_name
            """)

            return cursor.fetchall()

    def update_employee(
        self,
        employee_id,
        first_name,
        last_name,
        email,
        phone,
        gender,
        date_of_birth,
        joining_date,
        job_title,
        department_id,
        salary,
        employment_status
    ):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                UPDATE employees
                SET
                    first_name = ?,
                    last_name = ?,
                    email = ?,
                    phone = ?,
                    gender = ?,
                    date_of_birth = ?,
                    joining_date = ?,
                    job_title = ?,
                    department_id = ?,
                    salary = ?,
                    employment_status = ?
                WHERE employee_id = ?
            """, (
                first_name,
                last_name,
                email,
                phone,
                gender,
                date_of_birth,
                joining_date,
                job_title,
                department_id,
                salary,
                employment_status,
                employee_id
            ))

            connection.commit()

            return cursor.rowcount > 0

    def delete_employee(self, employee_id):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute(
                "DELETE FROM processed_gmail_messages WHERE leave_id IN (SELECT leave_id FROM leaves WHERE employee_id = ?)",
                (employee_id,),
            )
            cursor.execute("DELETE FROM leaves WHERE employee_id = ?", (employee_id,))
            cursor.execute("DELETE FROM attendance WHERE employee_id = ?", (employee_id,))
            cursor.execute("DELETE FROM payroll WHERE employee_id = ?", (employee_id,))
            cursor.execute("DELETE FROM performance WHERE employee_id = ?", (employee_id,))
            cursor.execute("DELETE FROM performance_reviews WHERE employee_id = ?", (employee_id,))
            cursor.execute(
                "DELETE FROM task_updates WHERE task_id IN (SELECT task_id FROM tasks WHERE assigned_to = ?)",
                (employee_id,),
            )
            cursor.execute("DELETE FROM tasks WHERE assigned_to = ?", (employee_id,))
            cursor.execute(
                "UPDATE users SET employee_id = NULL, is_active = 0 WHERE employee_id = ?",
                (employee_id,),
            )
            cursor.execute(
                "DELETE FROM employees WHERE employee_id = ?",
                (employee_id,),
            )

            connection.commit()

            return cursor.rowcount > 0

    def search_employees(self, keyword):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            search_value = f"%{keyword}%"

            cursor.execute("""
                SELECT
                    e.employee_id,
                    e.first_name,
                    e.last_name,
                    e.email,
                    e.phone,
                    e.job_title,
                    d.department_name,
                    e.salary,
                    e.employment_status
                FROM employees e
                LEFT JOIN departments d
                    ON e.department_id = d.department_id
                WHERE
                    e.first_name LIKE ?
                    OR e.last_name LIKE ?
                    OR e.email LIKE ?
                ORDER BY e.employee_id DESC
            """, (
                search_value,
                search_value,
                search_value
            ))

            return cursor.fetchall()
