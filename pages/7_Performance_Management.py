
import streamlit as st
import pandas as pd

from datetime import date
from models.performance import Performance
from utils.authentication import require_role, logout


st.set_page_config(
    page_title="Performance Management",
    page_icon="📈",
    layout="wide"
)

user = require_role(["Admin", "HR"])

performance = Performance()

st.title("📈 Performance Management")
st.caption("Manage employee performance reviews and feedback.")

# --------------------------------
# ADD PERFORMANCE REVIEW
# --------------------------------

st.subheader("Add Performance Review")

employees = performance.get_employees()

if not employees:
    st.warning("No active employees found. Add employees first.")
else:
    employee_options = {
        f"{emp[1]} {emp[2]} - {emp[3]} (EMP{emp[0]:04d})": emp[0]
        for emp in employees
    }

    with st.form("performance_form"):

        selected_employee = st.selectbox(
            "Select Employee",
            options=list(employee_options.keys())
        )

        col1, col2 = st.columns(2)

        with col1:
            review_date = st.date_input(
                "Review Date",
                value=date.today(),
                max_value=date.today()
            )

        with col2:
            rating = st.select_slider(
                "Performance Rating",
                options=[1, 2, 3, 4, 5],
                value=3
            )

        rating_labels = {
            1: "Poor",
            2: "Needs Improvement",
            3: "Average",
            4: "Good",
            5: "Excellent"
        }

        st.info(
            f"Selected Rating: {rating}/5 - "
            f"{rating_labels[rating]}"
        )

        comments = st.text_area(
            "Review Comments",
            placeholder="Enter employee performance feedback..."
        )

        submitted = st.form_submit_button(
            "Submit Performance Review",
            use_container_width=True
        )

        if submitted:
            try:
                employee_id = employee_options[selected_employee]

                review_id = performance.add_review(
                    employee_id,
                    review_date.isoformat(),
                    rating,
                    comments
                )

                st.success(
                    f"Performance review added successfully! "
                    f"Review ID: {review_id}"
                )

                st.rerun()

            except ValueError as error:
                st.error(str(error))

            except Exception as error:
                st.error(f"Unable to add review: {error}")


st.divider()

# --------------------------------
# PERFORMANCE SUMMARY
# --------------------------------

st.subheader("Performance Overview")

total, average, high, low = (
    performance.get_performance_summary()
)

col1, col2, col3, col4 = st.columns(4)

col1.metric("Total Reviews", total)
col2.metric("Average Rating", f"{average}/5")
col3.metric("High Ratings (4–5)", high)
col4.metric("Low Ratings (1–2)", low)

st.divider()

# --------------------------------
# PERFORMANCE RECORDS
# --------------------------------

st.subheader("Performance Review Records")

reviews = performance.get_all_reviews()

if reviews:

    columns = [
        "Review ID",
        "Employee ID",
        "First Name",
        "Last Name",
        "Job Title",
        "Department",
        "Review Date",
        "Rating",
        "Comments"
    ]

    df = pd.DataFrame(reviews, columns=columns)

    df["Employee ID"] = df["Employee ID"].apply(
        lambda value: f"EMP{value:04d}"
    )

    df["Rating"] = df["Rating"].apply(
        lambda value: f"{value}/5"
    )

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True
    )

    csv_data = pd.DataFrame(
        reviews, columns=columns
    ).to_csv(index=False).encode("utf-8")

    st.download_button(
        "Download Performance Report",
        data=csv_data,
        file_name="performance_report.csv",
        mime="text/csv"
    )

else:
    st.info("No performance reviews available yet.")

st.divider()

# --------------------------------
# EMPLOYEE PERFORMANCE HISTORY
# --------------------------------

st.subheader("Employee Performance History")

if employees:

    history_employee = st.selectbox(
        "Choose Employee",
        options=list(employee_options.keys()),
        key="history_employee"
    )

    employee_id = employee_options[history_employee]

    history = performance.get_employee_reviews(employee_id)

    if history:

        history_df = pd.DataFrame(
            history,
            columns=[
                "Review ID",
                "Review Date",
                "Rating",
                "Comments"
            ]
        )

        st.dataframe(
            history_df,
            use_container_width=True,
            hide_index=True
        )

        employee_average = sum(
            item[2] for item in history
        ) / len(history)

        st.metric(
            "Employee Average Rating",
            f"{employee_average:.2f}/5"
        )

    else:
        st.info("No performance history for this employee.")


st.divider()

# --------------------------------
# DELETE REVIEW
# --------------------------------

st.subheader("Delete Performance Review")

if reviews:

    review_options = {
        f"Review #{review[0]} - "
        f"{review[2]} {review[3]} - {review[6]}": review[0]
        for review in reviews
    }

    selected_review = st.selectbox(
        "Select Review to Delete",
        options=list(review_options.keys())
    )

    confirm_delete = st.checkbox(
        "I confirm that I want to delete this review."
    )

    if st.button("Delete Review", type="primary"):

        if confirm_delete:

            deleted = performance.delete_review(
                review_options[selected_review]
            )

            if deleted:
                st.success("Performance review deleted successfully!")
                st.rerun()
            else:
                st.error("Review not found.")

        else:
            st.warning("Please confirm before deleting.")

# --------------------------------
# LOGOUT
# --------------------------------

st.divider()

if st.button("Logout"):
    logout()
