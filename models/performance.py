from contextlib import closing
import sqlite3

from database import get_connection
from models.audit import AuditLog
from models.notification import Notification
from utils.permissions import get_user_id_for_employee


class Performance:

    RATING_LABELS = {
        1: "1 - Poor",
        2: "2 - Needs Improvement",
        3: "3 - Meets Expectations",
        4: "4 - Very Good",
        5: "5 - Excellent",
    }

    def get_employees(self, employee_ids=None):
        """Get active employees, optionally scoped to employee_ids."""
        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            if employee_ids is None:
                cursor.execute("""
                    SELECT employee_id, first_name, last_name, job_title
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
                    SELECT employee_id, first_name, last_name, job_title
                    FROM employees
                    WHERE employment_status = 'Active'
                      AND employee_id IN ({placeholders})
                    ORDER BY first_name
                    """,
                    tuple(employee_ids),
                )
            return cursor.fetchall()

    def add_review(self, employee_id, review_date, rating, comments):
        """Legacy single-score review insert (preserved for compatibility)."""
        if not 1 <= rating <= 5:
            raise ValueError("Rating must be between 1 and 5.")
        if not comments.strip():
            raise ValueError("Please enter review comments.")

        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO performance
                (employee_id, review_date, rating, comments)
                VALUES (?, ?, ?, ?)
            """, (employee_id, review_date, rating, comments.strip()))
            review_id = cursor.lastrowid
            conn.commit()
            return review_id

    def submit_evaluation(
        self,
        employee_id,
        reviewer_id,
        reviewer_role,
        review_period,
        task_completion,
        work_quality,
        punctuality,
        communication,
        teamwork,
        feedback,
        improvement_suggestions="",
        allow_revise=False,
    ):
        """Submit or revise a 5-criteria performance evaluation."""
        review_period = review_period.strip()
        if not review_period:
            raise ValueError("Review period is required.")
        if not feedback or not feedback.strip():
            raise ValueError("Written feedback is required.")

        scores = [task_completion, work_quality, punctuality, communication, teamwork]
        if any(not (1 <= int(s) <= 5) for s in scores):
            raise ValueError("All criteria ratings must be between 1 and 5.")

        overall = round(sum(int(s) for s in scores) / 5.0, 2)

        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT review_id FROM performance_reviews
                WHERE employee_id = ? AND reviewer_id = ? AND review_period = ?
                """,
                (employee_id, reviewer_id, review_period),
            )
            existing = cursor.fetchone()

            if existing and not allow_revise:
                raise ValueError(
                    "You have already submitted an evaluation for this employee and period. "
                    "Enable 'Revise existing review' to update it."
                )

            if existing and allow_revise:
                review_id = existing[0]
                cursor.execute(
                    """
                    UPDATE performance_reviews
                    SET task_completion_rating = ?,
                        work_quality_rating = ?,
                        punctuality_rating = ?,
                        communication_rating = ?,
                        teamwork_rating = ?,
                        overall_rating = ?,
                        feedback = ?,
                        improvement_suggestions = ?,
                        review_status = 'Revised',
                        revised_at = CURRENT_TIMESTAMP
                    WHERE review_id = ?
                    """,
                    (
                        int(task_completion),
                        int(work_quality),
                        int(punctuality),
                        int(communication),
                        int(teamwork),
                        overall,
                        feedback.strip(),
                        (improvement_suggestions or "").strip(),
                        review_id,
                    ),
                )
                action = "REVISE_PERFORMANCE_REVIEW"
            else:
                cursor.execute(
                    """
                    INSERT INTO performance_reviews (
                        employee_id, reviewer_id, reviewer_role, review_period,
                        task_completion_rating, work_quality_rating, punctuality_rating,
                        communication_rating, teamwork_rating, overall_rating,
                        feedback, improvement_suggestions, review_status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Submitted')
                    """,
                    (
                        employee_id,
                        reviewer_id,
                        reviewer_role,
                        review_period,
                        int(task_completion),
                        int(work_quality),
                        int(punctuality),
                        int(communication),
                        int(teamwork),
                        overall,
                        feedback.strip(),
                        (improvement_suggestions or "").strip(),
                    ),
                )
                review_id = cursor.lastrowid
                action = "SUBMIT_PERFORMANCE_REVIEW"

            conn.commit()

        Notification.notify_roles(
            ["HR"],
            "New Performance Evaluation",
            f"{reviewer_role} submitted a {overall}/5 evaluation for EMP{employee_id:04d} ({review_period}).",
            notification_type="performance",
            related_record_id=review_id,
        )
        emp_uid = get_user_id_for_employee(employee_id)
        if emp_uid:
            Notification.create(
                emp_uid,
                "Performance Feedback Published",
                f"Your {review_period} performance review ({overall}/5) has been submitted.",
                notification_type="performance",
                related_record_id=review_id,
            )
        AuditLog.log(
            reviewer_id,
            action,
            "performance_review",
            review_id,
            f"EMP{employee_id:04d} ({review_period}): {overall}/5",
        )
        return review_id, overall

    def get_evaluations(self, employee_ids=None):
        """Return 5-criteria performance evaluations, optionally scoped by employee_ids."""
        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            base = """
                SELECT
                    pr.review_id, pr.employee_id,
                    e.first_name || ' ' || e.last_name,
                    COALESCE(d.department_name, 'Unassigned'),
                    COALESCE(u.full_name, u.username, 'Reviewer'),
                    pr.reviewer_role,
                    pr.review_period,
                    pr.task_completion_rating, pr.work_quality_rating,
                    pr.punctuality_rating, pr.communication_rating,
                    pr.teamwork_rating, pr.overall_rating,
                    pr.feedback, pr.improvement_suggestions,
                    pr.review_status, pr.submitted_at
                FROM performance_reviews pr
                JOIN employees e ON pr.employee_id = e.employee_id
                LEFT JOIN departments d ON e.department_id = d.department_id
                LEFT JOIN users u ON pr.reviewer_id = u.user_id
            """
            if employee_ids is None:
                cursor.execute(base + " ORDER BY pr.submitted_at DESC")
            elif not employee_ids:
                return []
            else:
                placeholders = ",".join("?" for _ in employee_ids)
                cursor.execute(
                    base + f" WHERE pr.employee_id IN ({placeholders}) ORDER BY pr.submitted_at DESC",
                    tuple(employee_ids),
                )
            return cursor.fetchall()

    def get_all_reviews(self):
        """Get all legacy performance reviews."""
        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    p.performance_id, p.employee_id, e.first_name, e.last_name,
                    e.job_title, d.department_name, p.review_date, p.rating, p.comments
                FROM performance p
                JOIN employees e ON p.employee_id = e.employee_id
                LEFT JOIN departments d ON e.department_id = d.department_id
                ORDER BY p.review_date DESC
            """)
            return cursor.fetchall()

    def get_employee_reviews(self, employee_id):
        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT performance_id, review_date, rating, comments
                FROM performance
                WHERE employee_id = ?
                ORDER BY review_date DESC
            """, (employee_id,))
            return cursor.fetchall()

    def get_performance_summary(self, employee_ids=None):
        """Calculate performance statistics from structured evaluations (with legacy fallback)."""
        with closing(get_connection()) as conn:
            cursor = conn.cursor()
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
                    AVG(overall_rating),
                    SUM(CASE WHEN overall_rating >= 4 THEN 1 ELSE 0 END),
                    SUM(CASE WHEN overall_rating <= 2 THEN 1 ELSE 0 END)
                FROM performance_reviews
                {where}
                """,
                params,
            )
            result = cursor.fetchone()
            if result and (result[0] or 0) > 0:
                return (
                    result[0] or 0,
                    round(result[1] or 0, 2),
                    result[2] or 0,
                    result[3] or 0,
                )

            cursor.execute(
                f"""
                SELECT
                    COUNT(*),
                    AVG(rating),
                    SUM(CASE WHEN rating >= 4 THEN 1 ELSE 0 END),
                    SUM(CASE WHEN rating <= 2 THEN 1 ELSE 0 END)
                FROM performance
                {where}
                """,
                params,
            )
            res2 = cursor.fetchone()
            return (
                res2[0] or 0,
                round(res2[1] or 0, 2),
                res2[2] or 0,
                res2[3] or 0,
            )

    def delete_review(self, performance_id):
        with closing(get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM performance WHERE performance_id = ?", (performance_id,))
            deleted = cursor.rowcount > 0
            conn.commit()
            return deleted
