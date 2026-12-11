
from database import get_connection
from contextlib import closing


class Department:

    def add_department(self, department_name, description):

        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO departments
                (department_name, description)
                VALUES (?, ?)
            """, (department_name, description))

            connection.commit()

    def get_all_departments(self):

        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                SELECT * FROM departments
                ORDER BY department_id DESC
            """)

            return cursor.fetchall()

    def update_department(self, department_id, department_name, description):

        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                UPDATE departments
                SET department_name = ?, description = ?
                WHERE department_id = ?
            """, (department_name, description, department_id))

            connection.commit()

    def delete_department(self, department_id):

        with closing(get_connection()) as connection:
            cursor = connection.cursor()

            cursor.execute("""
                DELETE FROM departments
                WHERE department_id = ?
            """, (department_id,))

            connection.commit()
