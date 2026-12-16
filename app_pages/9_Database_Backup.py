import streamlit as st

from utils.backup import create_backup
from utils.authentication import require_role
from utils.ui import trigger_heroic_fx


user = require_role(["Admin"])

st.title("Database backup", icon=":material/backup:", anchor=False)
st.caption("Create and download a safe point-in-time snapshot of your WorkForce Pro SQLite database.")

with st.container(border=True):
    st.info(
        "Only Admin users can generate and download database backups.",
        icon=":material/admin_panel_settings:",
    )

    if st.button(
        "Create database backup",
        icon=":material/cloud_download:",
        type="primary",
    ):
        try:
            backup_path = create_backup()
            st.balloons()
            st.toast(f"Backup created: {backup_path.name}", icon=":material/backup:")
            st.success(f"Backup created: `{backup_path.name}`", icon=":material/check_circle:")

            with open(backup_path, "rb") as backup_file:
                st.download_button(
                    label="Download backup file",
                    data=backup_file,
                    file_name=backup_path.name,
                    mime="application/octet-stream",
                    icon=":material/download:",
                )
        except Exception as error:
            st.error(f"Backup failed: {error}", icon=":material/error:")
