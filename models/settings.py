from contextlib import closing
from database import get_connection


class SystemSettings:
    """Read and update configurable workspace policies."""

    @staticmethod
    def get_setting(key, default=None):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT setting_value FROM system_settings WHERE setting_key = ?",
                (key,),
            )
            row = cursor.fetchone()
            return row[0] if row else default

    @staticmethod
    def get_all_settings():
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute("SELECT setting_key, setting_value FROM system_settings")
            return dict(cursor.fetchall())

    @staticmethod
    def set_setting(key, value):
        with closing(get_connection()) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO system_settings (setting_key, setting_value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(setting_key) DO UPDATE SET
                    setting_value = excluded.setting_value,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (key, str(value)),
            )
            connection.commit()
