from contextlib import closing
from database import get_connection


class AuditLog:
    """Record and query security and operational audit trails."""

    @staticmethod
    def log(user_id, action, entity_type, entity_id=None, details=None):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO audit_logs (user_id, action, entity_type, entity_id, details)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, action, entity_type, str(entity_id) if entity_id is not None else None, details),
            )
            connection.commit()

    @staticmethod
    def get_logs(limit=200, action_filter=None, entity_filter=None):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            query = """
                SELECT a.audit_id, COALESCE(u.username, 'System'), COALESCE(u.role, '-'),
                       a.action, a.entity_type, a.entity_id, a.details, a.created_at
                FROM audit_logs a
                LEFT JOIN users u ON a.user_id = u.user_id
                WHERE 1=1
            """
            params = []
            if action_filter and action_filter != "All":
                query += " AND a.action = ?"
                params.append(action_filter)
            if entity_filter and entity_filter != "All":
                query += " AND a.entity_type = ?"
                params.append(entity_filter)
            query += " ORDER BY a.audit_id DESC LIMIT ?"
            params.append(int(limit))
            cursor.execute(query, tuple(params))
            return cursor.fetchall()
