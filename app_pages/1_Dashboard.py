from dashboards.admin_dashboard import render_admin_dashboard
from dashboards.employee_dashboard import render_employee_dashboard
from dashboards.hr_dashboard import render_hr_dashboard
from dashboards.manager_dashboard import render_manager_dashboard
from dashboards.team_leader_dashboard import render_team_leader_dashboard
from utils.authentication import require_login


user = require_login()
role = user.get("role", "Employee")

if role == "Admin":
    render_admin_dashboard(user)
elif role == "HR":
    render_hr_dashboard(user)
elif role == "Manager":
    render_manager_dashboard(user)
elif role == "Team Leader":
    render_team_leader_dashboard(user)
else:
    render_employee_dashboard(user)
