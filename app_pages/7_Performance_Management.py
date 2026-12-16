from datetime import date

import pandas as pd
import streamlit as st

from models.performance import Performance
from utils.authentication import require_role
from utils.permissions import get_authorized_employee_ids
from utils.ui import trigger_heroic_fx


user = require_role(["Admin", "HR", "Manager", "Team Leader"])
perf = Performance()

allowed_ids = get_authorized_employee_ids(user)
can_evaluate = user["role"] in ("Admin", "Manager", "Team Leader")

st.title("Performance management", icon=":material/trending_up:", anchor=False)
if user["role"] in ("Admin", "HR"):
    st.caption("Company-wide employee performance evaluations submitted by Team Leaders and Managers.")
else:
    st.caption(f"Evaluate employees in your assigned {user['role']} team and submit ratings to HR.")

total, avg_rating, high_cnt, low_cnt = perf.get_performance_summary(allowed_ids)
with st.grid(4, gap="medium"):
    st.metric("Total evaluations", total, border=True, height="stretch")
    st.metric("Average rating", f"{avg_rating}/5" if total else "—", border=True, height="stretch")
    st.metric(":green[:material/star:] High performers (4+)", high_cnt, border=True, height="stretch")
    st.metric(":orange[:material/trending_down:] Needs support (≤2)", low_cnt, border=True, height="stretch")

st.space("small")

if can_evaluate:
    employees = perf.get_employees(allowed_ids)
    with st.expander("Submit employee performance evaluation", icon=":material/rate_review:", expanded=False):
        if not employees:
            st.warning("No active employees are assigned to your scope yet.")
        else:
            emp_opts = {
                f"EMP{e[0]:04d} - {e[1]} {e[2]} ({e[3] or 'Staff'})": e[0]
                for e in employees
            }
            default_period = date.today().strftime("%Y-%m")

            with st.form("perf_eval_form", clear_on_submit=True):
                c_top1, c_top2 = st.columns(2)
                with c_top1:
                    sel_emp = st.selectbox("Select employee", list(emp_opts.keys()))
                with c_top2:
                    review_period = st.text_input("Review period", value=default_period, placeholder="e.g., 2026-12 or Q4-2026")

                st.caption("Rate each criterion from 1 (Poor) to 5 (Excellent):")
                r1, r2, r3, r4, r5 = st.columns(5)
                with r1:
                    s_task = st.selectbox("Task completion", [1, 2, 3, 4, 5], index=2)
                with r2:
                    s_qual = st.selectbox("Work quality", [1, 2, 3, 4, 5], index=2)
                with r3:
                    s_punc = st.selectbox("Punctuality", [1, 2, 3, 4, 5], index=2)
                with r4:
                    s_comm = st.selectbox("Communication", [1, 2, 3, 4, 5], index=2)
                with r5:
                    s_team = st.selectbox("Teamwork", [1, 2, 3, 4, 5], index=2)

                feedback = st.text_area("Written feedback", placeholder="Key strengths and achievements...")
                suggestions = st.text_area("Improvement suggestions (optional)", placeholder="Areas for growth...")
                allow_revise = st.checkbox("Revise existing review if already submitted for this period")

                if st.form_submit_button("Submit evaluation", icon=":material/send:", type="primary", width="stretch"):
                    try:
                        rid, overall = perf.submit_evaluation(
                            emp_opts[sel_emp],
                            user["user_id"],
                            user["role"],
                            review_period,
                            s_task,
                            s_qual,
                            s_punc,
                            s_comm,
                            s_team,
                            feedback,
                            improvement_suggestions=suggestions,
                            allow_revise=allow_revise,
                        )
                        trigger_heroic_fx(
                            f"Evaluation REV{rid:04d} saved ({overall}/5)!",
                            effect="balloons",
                            icon=":material/star:",
                        )
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))

st.subheader("Evaluation history", icon=":material/fact_check:", anchor=False)
evals = perf.get_evaluations(allowed_ids)
if evals:
    df = pd.DataFrame(
        [
            {
                "Review ID": f"REV{r[0]:04d}",
                "Employee ID": f"EMP{r[1]:04d}",
                "Employee": r[2],
                "Department": r[3],
                "Reviewer": f"{r[4]} ({r[5]})",
                "Period": r[6],
                "Task": r[7],
                "Quality": r[8],
                "Punctuality": r[9],
                "Comm.": r[10],
                "Teamwork": r[11],
                "Overall": r[12],
                "Status": r[15],
                "Feedback": r[13],
                "Submitted": r[16],
            }
            for r in evals
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)
    st.download_button(
        "Export evaluations CSV",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name="performance_evaluations.csv",
        mime="text/csv",
        icon=":material/download:",
    )
else:
    st.info("No performance evaluations recorded yet.", icon=":material/info:")
