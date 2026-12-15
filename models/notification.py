from contextlib import closing
from database import get_connection


class Notification:
    """In-app notification persistence and retrieval."""

    @staticmethod
    def create(recipient_user_id, title, message, notification_type="info", related_record_id=None):
        if not recipient_user_id:
            return None
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO notifications
                    (recipient_user_id, title, message, notification_type, related_record_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    recipient_user_id,
                    title,
                    message,
                    notification_type,
                    str(related_record_id) if related_record_id is not None else None,
                ),
            )
            nid = cursor.lastrowid
            connection.commit()
            return nid

    @staticmethod
    def notify_roles(roles, title, message, notification_type="info", related_record_id=None):
        if not roles:
            return
        placeholders = ",".join("?" for _ in roles)
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                f"SELECT user_id FROM users WHERE role IN ({placeholders}) AND is_active = 1",
                tuple(roles),
            )
            user_ids = [row[0] for row in cursor.fetchall()]
            for uid in user_ids:
                cursor.execute(
                    """
                    INSERT INTO notifications
                        (recipient_user_id, title, message, notification_type, related_record_id)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        uid,
                        title,
                        message,
                        notification_type,
                        str(related_record_id) if related_record_id is not None else None,
                    ),
                )
            connection.commit()

    @staticmethod
    def get_for_user(user_id, unread_only=False, limit=100):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            query = """
                SELECT notification_id, title, message, notification_type,
                       related_record_id, is_read, created_at
                FROM notifications
                WHERE recipient_user_id = ?
            """
            if unread_only:
                query += " AND is_read = 0"
            query += " ORDER BY notification_id DESC LIMIT ?"
            cursor.execute(query, (user_id, int(limit)))
            return cursor.fetchall()

    @staticmethod
    def get_unread_count(user_id):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT COUNT(*) FROM notifications WHERE recipient_user_id = ? AND is_read = 0",
                (user_id,),
            )
            row = cursor.fetchone()
            return row[0] if row else 0

    @staticmethod
    def mark_read(notification_id, user_id):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                "UPDATE notifications SET is_read = 1 WHERE notification_id = ? AND recipient_user_id = ?",
                (notification_id, user_id),
            )
            connection.commit()
            return cursor.rowcount > 0

    @staticmethod
    def mark_all_read(user_id):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                "UPDATE notifications SET is_read = 1 WHERE recipient_user_id = ? AND is_read = 0",
                (user_id,),
            )
            connection.commit()
            return cursor.rowcount
