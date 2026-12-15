from contextlib import closing
import sqlite3


def _existing_columns(cursor, table_name):
    cursor.execute(f"PRAGMA table_info({table_name})")
    return {row[1] for row in cursor.fetchall()}


def _add_column_if_missing(cursor, table_name, column_name, column_def):
    if column_name not in _existing_columns(cursor, table_name):
        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}")


def run_migrations(connection: sqlite3.Connection):
    """Safely and idempotently upgrade the SQLite schema for WorkForce Pro v2."""
    cursor = connection.cursor()

    # 1. Extend users table
    _add_column_if_missing(cursor, "users", "is_active", "INTEGER NOT NULL DEFAULT 1")
    _add_column_if_missing(cursor, "users", "full_name", "TEXT")
    _add_column_if_missing(cursor, "users", "department_id", "INTEGER")
    _add_column_if_missing(cursor, "users", "team_id", "INTEGER")

    # 2. Extend employees table
    _add_column_if_missing(cursor, "employees", "team_id", "INTEGER")
    _add_column_if_missing(cursor, "employees", "manager_id", "INTEGER")
    _add_column_if_missing(cursor, "employees", "team_leader_id", "INTEGER")
    _add_column_if_missing(cursor, "employees", "annual_leave_balance", "REAL NOT NULL DEFAULT 12")
    _add_column_if_missing(cursor, "employees", "sick_leave_balance", "REAL NOT NULL DEFAULT 6")
    _add_column_if_missing(cursor, "employees", "casual_leave_balance", "REAL NOT NULL DEFAULT 6")

    # 3. Extend attendance table
    _add_column_if_missing(cursor, "attendance", "total_hours", "REAL")
    _add_column_if_missing(cursor, "attendance", "required_hours", "REAL NOT NULL DEFAULT 8.0")
    _add_column_if_missing(cursor, "attendance", "shortfall_hours", "REAL")
    _add_column_if_missing(cursor, "attendance", "work_status", "TEXT")
    _add_column_if_missing(cursor, "attendance", "break_minutes", "INTEGER NOT NULL DEFAULT 0")

    # 4. Extend leaves table
    _add_column_if_missing(cursor, "leaves", "attachment_name", "TEXT")
    _add_column_if_missing(cursor, "leaves", "attachment_data", "BLOB")
    _add_column_if_missing(cursor, "leaves", "approved_by", "INTEGER")
    _add_column_if_missing(cursor, "leaves", "approver_role", "TEXT")
    _add_column_if_missing(cursor, "leaves", "decision_note", "TEXT")
    _add_column_if_missing(cursor, "leaves", "updated_at", "TIMESTAMP")

    # 5. Teams Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS teams (
            team_id INTEGER PRIMARY KEY AUTOINCREMENT,
            team_name TEXT UNIQUE NOT NULL,
            department_id INTEGER,
            manager_id INTEGER,
            team_leader_id INTEGER,
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (department_id) REFERENCES departments(department_id),
            FOREIGN KEY (manager_id) REFERENCES users(user_id),
            FOREIGN KEY (team_leader_id) REFERENCES users(user_id)
        )
    """)

    # 6. Tasks Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            task_id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_title TEXT NOT NULL,
            task_description TEXT,
            instructions TEXT,
            assigned_by INTEGER NOT NULL,
            assigned_by_role TEXT NOT NULL,
            assigned_to INTEGER NOT NULL,
            team_id INTEGER,
            assigned_date DATE NOT NULL,
            deadline DATE NOT NULL,
            priority TEXT NOT NULL DEFAULT 'Medium',
            status TEXT NOT NULL DEFAULT 'Assigned',
            completion_date DATE,
            completion_notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (assigned_by) REFERENCES users(user_id),
            FOREIGN KEY (assigned_to) REFERENCES employees(employee_id),
            FOREIGN KEY (team_id) REFERENCES teams(team_id)
        )
    """)

    # 7. Task Comments / Updates Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS task_updates (
            update_id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            comment TEXT,
            old_status TEXT,
            new_status TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (task_id) REFERENCES tasks(task_id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)

    # 8. Performance Reviews Table (5-criteria evaluation)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS performance_reviews (
            review_id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            reviewer_id INTEGER NOT NULL,
            reviewer_role TEXT NOT NULL,
            review_period TEXT NOT NULL,
            task_completion_rating INTEGER NOT NULL,
            work_quality_rating INTEGER NOT NULL,
            punctuality_rating INTEGER NOT NULL,
            communication_rating INTEGER NOT NULL,
            teamwork_rating INTEGER NOT NULL,
            overall_rating REAL NOT NULL,
            feedback TEXT NOT NULL,
            improvement_suggestions TEXT,
            review_status TEXT NOT NULL DEFAULT 'Submitted',
            submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            revised_at TIMESTAMP,
            FOREIGN KEY (employee_id) REFERENCES employees(employee_id),
            FOREIGN KEY (reviewer_id) REFERENCES users(user_id),
            UNIQUE(employee_id, reviewer_id, review_period)
        )
    """)

    # 9. Notifications Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient_user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            notification_type TEXT NOT NULL DEFAULT 'info',
            related_record_id TEXT,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (recipient_user_id) REFERENCES users(user_id)
        )
    """)

    # 10. Audit Logs Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id TEXT,
            details TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)

    # 11. System Settings Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS system_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    defaults = [
        ("company_timezone", "Asia/Kolkata"),
        ("required_daily_hours", "8.0"),
        ("break_minutes", "0"),
        ("late_cutoff_time", "09:15"),
        ("leave_approval_policy", "HR_ONLY"),
        ("custom_leave_types", ""),
    ]
    for key, val in defaults:
        cursor.execute(
            "INSERT OR IGNORE INTO system_settings (setting_key, setting_value) VALUES (?, ?)",
            (key, val),
        )

    # Helpful indexes
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_assigned_to ON tasks(assigned_to)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(recipient_user_id, is_read)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_perf_reviews_emp ON performance_reviews(employee_id)")

    connection.commit()
