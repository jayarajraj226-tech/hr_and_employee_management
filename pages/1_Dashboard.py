
import streamlit as st

from utils.authentication import require_login, logout

st.set_page_config(
    page_title="WorkForce Pro Dashboard",
    page_icon="👥",
    layout="wide"
)

user = require_login()

st.title("WorkForce Pro Dashboard")

st.write(f"Welcome, {user['username']}!")

st.write(f"Role: {user['role']}")

if st.button("Logout"):
    logout()
