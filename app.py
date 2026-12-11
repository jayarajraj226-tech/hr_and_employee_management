
import streamlit as st

from config import APP_NAME
from database import create_tables
from utils.authentication import authenticate_user, logout


st.set_page_config(
    page_title=APP_NAME,
    page_icon="👥",
    layout="wide"
)

create_tables()


def login_page():

    st.title("WorkForce Pro")
    st.subheader("Employee & HR Management System")

    st.write("Welcome! Please log in to your account.")

    with st.form("login_form"):

        username = st.text_input("Username")

        password = st.text_input(
            "Password",
            type="password"
        )

        submitted = st.form_submit_button(
            "Login",
            use_container_width=True
        )

        if submitted:

            if not username or not password:
                st.error("Please enter username and password.")

            else:
                user = authenticate_user(username, password)

                if user:
                    st.session_state["user"] = user
                    st.success("Login successful!")
                    st.rerun()

                else:
                    st.error("Invalid username or password.")


def home_page():

    user = st.session_state["user"]

    st.title("WorkForce Pro Dashboard")

    st.success(
        f"Welcome, {user['username']}!"
    )

    st.write(f"Your role: **{user['role']}**")

    st.info("Authentication system is working.")

    if st.button("Logout"):
        logout()


if "user" in st.session_state:
    home_page()
else:
    login_page()
