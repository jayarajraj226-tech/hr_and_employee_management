
import streamlit as st

from utils.backup import create_backup
from utils.authentication import require_role, logout

from utils.ui import load_css

load_css()

st.set_page_config(
    page_title="Database Backup",
    page_icon="💾",
    layout="wide"
)

user = require_role(["Admin"])

st.title("💾 Database Backup")

st.write(
    "Create a backup of your WorkForce Pro database."
)

st.warning(
    "Only Admin users can create database backups."
)

if st.button("Create Database Backup", type="primary"):

    try:
        backup_path = create_backup()

        st.success("Database backup created successfully!")

        st.write("Backup file:", backup_path.name)

        with open(backup_path, "rb") as backup_file:

            st.download_button(
                label="Download Database Backup",
                data=backup_file,
                file_name=backup_path.name,
                mime="application/octet-stream"
            )

    except Exception as error:
        st.error(f"Backup failed: {error}")


st.divider()

if st.button("Logout"):
    logout()
