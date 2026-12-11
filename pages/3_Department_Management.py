
import streamlit as st

from models.department import Department
from utils.authentication import require_role, logout

st.set_page_config(
    page_title="Department Management",
    page_icon="🏢",
    layout="wide"
)

user = require_role(["Admin", "HR"])

department = Department()

st.title("🏢 Department Management")
st.write("Manage company departments.")

# Add Department
st.subheader("Add New Department")

with st.form("department_form"):

    department_name = st.text_input("Department Name")
    description = st.text_area("Department Description")

    submitted = st.form_submit_button("Add Department")

    if submitted:

        if not department_name.strip():
            st.error("Department name is required.")

        else:
            try:
                department.add_department(
                    department_name.strip(),
                    description.strip()
                )

                st.success("Department added successfully!")
                st.rerun()

            except Exception as error:
                st.error(f"Unable to add department: {error}")


st.divider()

# Display Departments
st.subheader("Department List")

departments = department.get_all_departments()

if departments:

    st.dataframe(
        departments,
        use_container_width=True,
        column_config={
            "department_id": "Department ID",
            "department_name": "Department Name",
            "description": "Description"
        }
    )

else:
    st.info("No departments found.")

# Update Department
st.divider()
st.subheader("Update Department")

if departments:

    department_options = {
        f"{row[1]} (ID: {row[0]})": row
        for row in departments
    }

    selected = st.selectbox(
        "Select Department",
        list(department_options.keys())
    )

    selected_department = department_options[selected]

    with st.form("update_department_form"):

        new_name = st.text_input(
            "Department Name",
            value=selected_department[1]
        )

        new_description = st.text_area(
            "Description",
            value=selected_department[2] or ""
        )

        update = st.form_submit_button("Update Department")

        if update:

            if not new_name.strip():
                st.error("Department name is required.")

            else:
                try:
                    department.update_department(
                        selected_department[0],
                        new_name.strip(),
                        new_description.strip()
                    )

                    st.success("Department updated successfully!")
                    st.rerun()

                except Exception as error:
                    st.error(f"Update failed: {error}")


    # Delete Department
    st.divider()
    st.subheader("Delete Department")

    delete_id = st.selectbox(
        "Select department to delete",
        options=list(department_options.keys()),
        key="delete_department"
    )

    if st.button("Delete Department", type="primary"):

        try:
            department.delete_department(
                department_options[delete_id][0]
            )

            st.success("Department deleted successfully!")
            st.rerun()

        except Exception:
            st.error(
                "Cannot delete this department because employees "
                "may be assigned to it."
            )

if st.button("Logout"):
    logout()
