from contextlib import closing
from datetime import date, timedelta

from database import create_tables, get_connection
import models.audit as audit_mod
import models.leave as leave_mod
import models.performance as perf_mod
import models.task as task_mod
import models.team as team_mod
import utils.authentication as auth


def seed_demo_workspace(actor_user_id=None):
    """Idempotently populate sample departments, teams, employees, users, attendance, leaves, tasks, and reviews."""
    create_tables()

    with closing(get_connection()) as conn:
        cur = conn.cursor()

        # 1. Departments
        depts = [
            ("Engineering", "Product & Platform Engineering"),
            ("Human Resources", "People Operations & Talent"),
            ("Sales & Marketing", "Growth & Client Success"),
        ]
        for name, desc in depts:
            cur.execute(
                "INSERT OR IGNORE INTO departments (department_name, description) VALUES (?, ?)",
                (name, desc),
            )
        conn.commit()

        dept_ids = {
            r[1]: r[0]
            for r in cur.execute("SELECT department_id, department_name FROM departments").fetchall()
        }

        # 2. Sample Employees
        sample_emps = [
            ("Rajesh", "Kumar", "rajesh.mgr@company.com", "9876543211", "Male", "1989-11-20", "2023-06-15", "Engineering Manager", dept_ids["Engineering"], 95000),
            ("Meera", "Iyer", "meera.tl@company.com", "9876543212", "Female", "1993-08-04", "2024-01-10", "Team Lead", dept_ids["Engineering"], 80000),
            ("Asha", "Rao", "asha.dev@company.com", "9876543213", "Female", "1997-02-18", "2025-02-01", "Software Engineer", dept_ids["Engineering"], 60000),
            ("Vikram", "Das", "vikram.sales@company.com", "9876543214", "Male", "1995-07-22", "2025-04-10", "Account Executive", dept_ids["Sales & Marketing"], 55000),
        ]
        for fn, ln, em, ph, gen, dob, jd, jt, did, sal in sample_emps:
            cur.execute(
                """
                INSERT OR IGNORE INTO employees
                    (first_name, last_name, email, phone, gender, date_of_birth, joining_date, job_title, department_id, salary, employment_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Active')
                """,
                (fn, ln, em, ph, gen, dob, jd, jt, did, sal),
            )
        conn.commit()

        emp_ids = {
            r[1]: r[0]
            for r in cur.execute("SELECT employee_id, email FROM employees").fetchall()
        }

    # 3. Sample User Accounts (Manager, Team Leader, Employees)
    def ensure_user(username, password, role, full_name, emp_id=None, dept_id=None):
        with closing(get_connection()) as conn:
            row = conn.execute("SELECT user_id FROM users WHERE username = ?", (username,)).fetchone()
            if row:
                return row[0]
        return auth.create_user(
            username,
            password,
            role,
            employee_id=emp_id,
            full_name=full_name,
            department_id=dept_id,
        )

    mgr_uid = ensure_user("mgr_rajesh", "WorkForce@123", "Manager", "Rajesh Kumar", emp_id=emp_ids["rajesh.mgr@company.com"], dept_id=dept_ids["Engineering"])
    tl_uid = ensure_user("tl_meera", "WorkForce@123", "Team Leader", "Meera Iyer", emp_id=emp_ids["meera.tl@company.com"], dept_id=dept_ids["Engineering"])
    asha_uid = ensure_user("asha_emp", "WorkForce@123", "Employee", "Asha Rao", emp_id=emp_ids["asha.dev@company.com"], dept_id=dept_ids["Engineering"])
    vikram_uid = ensure_user("vikram_emp", "WorkForce@123", "Employee", "Vikram Das", emp_id=emp_ids["vikram.sales@company.com"], dept_id=dept_ids["Sales & Marketing"])

    # 4. Teams & Member Assignments
    tm = team_mod.Team()
    with closing(get_connection()) as conn:
        t1 = conn.execute("SELECT team_id FROM teams WHERE team_name = 'Backend Team'").fetchone()
        t2 = conn.execute("SELECT team_id FROM teams WHERE team_name = 'Growth Team'").fetchone()
    team1_id = t1[0] if t1 else tm.create_team("Backend Team", dept_ids["Engineering"], mgr_uid, tl_uid, "Core API & platform services")
    team2_id = t2[0] if t2 else tm.create_team("Growth Team", dept_ids["Sales & Marketing"], None, None, "Enterprise sales & marketing")

    asha_eid = emp_ids["asha.dev@company.com"]
    vikram_eid = emp_ids["vikram.sales@company.com"]

    tm.assign_employee(asha_eid, team1_id)
    tm.assign_employee(vikram_eid, team2_id)

    with closing(get_connection()) as conn:
        conn.execute("UPDATE users SET team_id = ? WHERE user_id = ?", (team1_id, tl_uid))
        conn.commit()

    # 5. Attendance Records
    today = date.today()
    yesterday = (today - timedelta(days=1)).isoformat()
    two_days_ago = (today - timedelta(days=2)).isoformat()
    today_iso = today.isoformat()

    att_seed = [
        (asha_eid, two_days_ago, "09:00:00", "17:30:00", "Present", 8.5, 8.0, 0.0, "Completed"),
        (asha_eid, yesterday, "09:30:00", "16:00:00", "Late", 6.5, 8.0, 1.5, "Shortfall"),
        (asha_eid, today_iso, "09:05:00", None, "Present", None, 8.0, None, "Incomplete Attendance"),
        (vikram_eid, yesterday, None, None, "Absent", 0.0, 8.0, 8.0, "Absent"),
    ]
    with closing(get_connection()) as conn:
        for eid, adt, cin, cout, st_val, th, rh, sf, ws in att_seed:
            conn.execute(
                """
                INSERT OR IGNORE INTO attendance
                    (employee_id, attendance_date, check_in, check_out, status, total_hours, required_hours, shortfall_hours, work_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (eid, adt, cin, cout, st_val, th, rh, sf, ws),
            )
        conn.commit()

    # 6. Leave Requests
    lv = leave_mod.Leave()
    with closing(get_connection()) as conn:
        cnt_lv = conn.execute("SELECT COUNT(*) FROM leaves WHERE employee_id = ?", (asha_eid,)).fetchone()[0]
    if cnt_lv == 0:
        lv.apply_leave(
            asha_eid,
            "Annual Leave",
            (today + timedelta(days=3)).isoformat(),
            (today + timedelta(days=4)).isoformat(),
            "Family function out of town",
            actor_user_id=asha_uid,
        )
        lid2 = lv.apply_leave(
            vikram_eid,
            "Sick Leave",
            (today + timedelta(days=1)).isoformat(),
            (today + timedelta(days=1)).isoformat(),
            "Dental appointment",
            actor_user_id=vikram_uid,
        )
        lv.update_leave_status(lid2, "Approved", approver_id=actor_user_id, approver_role="Admin", decision_note="Approved")

    # 7. Tasks
    tsk = task_mod.Task()
    with closing(get_connection()) as conn:
        cnt_tsk = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    if cnt_tsk == 0:
        t_a = tsk.create_task(
            "Build Attendance Export API",
            "Implement CSV and Excel export endpoints for HR reports.",
            tl_uid,
            "Team Leader",
            asha_eid,
            (today + timedelta(days=2)).isoformat(),
            priority="High",
            instructions="Ensure timezone is Asia/Kolkata.",
        )
        tsk.update_task_status(t_a, asha_uid, "In Progress", comment="Working on Excel sheet formatting")

        t_b = tsk.create_task(
            "Q4 Client Pipeline Review",
            "Prepare enterprise outreach summary for leadership.",
            mgr_uid,
            "Manager",
            vikram_eid,
            (today + timedelta(days=4)).isoformat(),
            priority="Medium",
        )
        tsk.update_task_status(t_b, vikram_uid, "Completed", comment="Report submitted", completion_notes="All client rows verified")

        with closing(get_connection()) as conn:
            conn.execute(
                """
                INSERT INTO tasks (task_title, task_description, assigned_by, assigned_by_role, assigned_to, assigned_date, deadline, priority, status)
                VALUES (?, ?, ?, 'Team Leader', ?, ?, ?, 'Critical', 'Overdue')
                """,
                (
                    "Security Patch Review",
                    "Audit authentication inputs and session guards.",
                    tl_uid,
                    asha_eid,
                    (today - timedelta(days=5)).isoformat(),
                    (today - timedelta(days=1)).isoformat(),
                ),
            )
            conn.commit()

    # 8. Performance Reviews
    pf = perf_mod.Performance()
    with closing(get_connection()) as conn:
        cnt_pr = conn.execute("SELECT COUNT(*) FROM performance_reviews").fetchone()[0]
    if cnt_pr == 0:
        period = today.strftime("%Y-%m")
        pf.submit_evaluation(asha_eid, tl_uid, "Team Leader", period, 5, 4, 4, 5, 5, "Strong delivery and collaboration.")
        pf.submit_evaluation(asha_eid, mgr_uid, "Manager", period, 5, 5, 5, 4, 5, "Consistent high-quality engineering work.")

    # 9. Payroll sample
    with closing(get_connection()) as conn:
        month_key = today.strftime("%Y-%m")
        conn.execute(
            """
            INSERT OR IGNORE INTO payroll (employee_id, salary_month, basic_salary, allowances, deductions, net_salary, payment_status)
            VALUES (?, ?, 60000, 5000, 2000, 63000, 'Paid')
            """,
            (asha_eid, month_key),
        )
        conn.commit()

    audit_mod.AuditLog.log(actor_user_id, "SEED_DEMO_DATA", "system", "demo", "Loaded sample Manager, TL, and Employee workspace data")
    return True
