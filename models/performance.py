
from database import get_connection


class Performance:

    def get_employees(self):
        """Get all active employees."""
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT employee_id, first_name, last_name, job_title
            FROM employees
            WHERE employment_status = 'Active'
            ORDER BY first_name
        """)

        employees = cursor.fetchall()
        conn.close()

        return employees

    def add_review(self, employee_id, review_date, rating, comments):
        """Add a performance review."""

        if not 1 <= rating <= 5:
            raise ValueError("Rating must be between 1 and 5.")

        if not comments.strip():
            raise ValueError("Please enter review comments.")

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO performance
            (employee_id, review_date, rating, comments)
            VALUES (?, ?, ?, ?)
        """, (employee_id, review_date, rating, comments.strip()))

        review_id = cursor.lastrowid

        conn.commit()
        conn.close()

        return review_id

    def get_all_reviews(self):
        """Get all performance reviews."""

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                p.performance_id,
                p.employee_id,
                e.first_name,
                e.last_name,
                e.job_title,
                d.department_name,
                p.review_date,
                p.rating,
                p.comments
            FROM performance p
            JOIN employees e
                ON p.employee_id = e.employee_id
            LEFT JOIN departments d
                ON e.department_id = d.department_id
            ORDER BY p.review_date DESC
        """)

        reviews = cursor.fetchall()
        conn.close()

        return reviews

    def get_employee_reviews(self, employee_id):
        """Get reviews for a particular employee."""

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                performance_id,
                review_date,
                rating,
                comments
            FROM performance
            WHERE employee_id = ?
            ORDER BY review_date DESC
        """, (employee_id,))

        reviews = cursor.fetchall()
        conn.close()

        return reviews

    def get_performance_summary(self):
        """Calculate performance statistics."""

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                COUNT(*),
                AVG(rating),
                SUM(CASE WHEN rating >= 4 THEN 1 ELSE 0 END),
                SUM(CASE WHEN rating <= 2 THEN 1 ELSE 0 END)
            FROM performance
        """)

        result = cursor.fetchone()
        conn.close()

        return (
            result[0] or 0,
            round(result[1] or 0, 2),
            result[2] or 0,
            result[3] or 0
        )

    def delete_review(self, performance_id):
        """Delete a performance review."""

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM performance
            WHERE performance_id = ?
        """, (performance_id,))

        deleted = cursor.rowcount

        conn.commit()
        conn.close()

        return deleted > 0
