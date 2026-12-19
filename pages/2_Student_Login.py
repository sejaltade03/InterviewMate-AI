
import streamlit as st
from utils.supabase_client import supabase

st.set_page_config(
    page_title="Student Login | InterviewMate AI",
    page_icon="🧠",
    layout="centered"
)

st.title("🧠 InterviewMate AI")
st.header("Student Login")

st.write("Welcome back! Login to continue your interview preparation.")

with st.form("student_login"):

    email = st.text_input("Email Address")

    password = st.text_input(
        "Password",
        type="password"
    )

    submitted = st.form_submit_button("Login")

    if submitted:

        if not email or not password:
            st.error("Please enter email and password.")

        else:
            try:
                response = supabase.auth.sign_in_with_password({
                    "email": email,
                    "password": password
                })

                if response.user:
                    st.session_state["logged_in"] = True
                    st.session_state["student_email"] = response.user.email
                    st.session_state["student_id"] = response.user.id

                    st.success("Login successful!")

                    st.switch_page("app.py")

            except Exception as e:
                st.error(f"Login failed: {e}")
