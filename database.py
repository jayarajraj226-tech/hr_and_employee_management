
import sqlite3
from config import DATABASE_PATH
from migrations.migrate_v2 import run_migrations


def get_connection():
    """Create and return an SQLite database connection."""
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_tables():
    """Create all application database tables."""

    connection = get_connection()
    cursor = connection.cursor()

    # 1. Users Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            employee_id INTEGER,
            company_gmail TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (employee_id)
                REFERENCES employees(employee_id)
        )
    """)

    # Migrate existing users table if new columns are missing
    cursor.execute("PRAGMA table_info(users)")
    user_columns = {row[1] for row in cursor.fetchall()}
    if "employee_id" not in user_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN employee_id INTEGER")
    if "company_gmail" not in user_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN company_gmail TEXT")

    # 2. Departments Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS departments (
            department_id INTEGER PRIMARY KEY AUTOINCREMENT,
            department_name TEXT UNIQUE NOT NULL,
            description TEXT
        )
    """)

    # 3. Employees Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS employees (
            employee_id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT,
            gender TEXT,
            date_of_birth DATE,
            joining_date DATE NOT NULL,
            job_title TEXT,
            department_id INTEGER,
            salary REAL NOT NULL DEFAULT 0,
            employment_status TEXT DEFAULT 'Active',
            FOREIGN KEY (department_id)
                REFERENCES departments(department_id)
        )
    """)

    # 4. Attendance Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            attendance_date DATE NOT NULL,
            check_in TIME,
            check_out TIME,
            status TEXT DEFAULT 'Present',
            FOREIGN KEY (employee_id)
                REFERENCES employees(employee_id),
            UNIQUE(employee_id, attendance_date)
        )
    """)

    # 5. Leaves Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS leaves (
            leave_id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            leave_type TEXT NOT NULL,
            start_date DATE NOT NULL,
            end_date DATE NOT NULL,
            reason TEXT,
            status TEXT DEFAULT 'Pending',
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (employee_id)
                REFERENCES employees(employee_id)
        )
    """)

    # 6. Payroll Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS payroll (
            payroll_id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            salary_month TEXT NOT NULL,
            basic_salary REAL NOT NULL,
            allowances REAL DEFAULT 0,
            deductions REAL DEFAULT 0,
            net_salary REAL NOT NULL,
            payment_status TEXT DEFAULT 'Pending',
            FOREIGN KEY (employee_id)
                REFERENCES employees(employee_id),
            UNIQUE(employee_id, salary_month)
        )
    """)

    # 7. Performance Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS performance (
            performance_id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            review_date DATE NOT NULL,
            rating REAL NOT NULL,
            comments TEXT,
            FOREIGN KEY (employee_id)
                REFERENCES employees(employee_id)
        )
    """)

    # 8. HR Gmail OAuth Tokens Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS hr_gmail_tokens (
            token_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            gmail_address TEXT NOT NULL,
            access_token TEXT NOT NULL,
            refresh_token TEXT,
            token_expiry TIMESTAMP,
            scope TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
        )
    """)

    # 9. Processed Gmail Leave Messages Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS processed_gmail_messages (
            message_id TEXT PRIMARY KEY,
            leave_id INTEGER,
            sender_email TEXT NOT NULL,
            processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (leave_id)
                REFERENCES leaves(leave_id)
        )
    """)

    connection.commit()
    run_migrations(connection)
    connection.close()

    print("All database tables created successfully!")


if __name__ == "__main__":
    create_tables()
