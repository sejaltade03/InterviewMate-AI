
from datetime import date
import streamlit as st
from utils.supabase_client import supabase

st.set_page_config(
    page_title="Student Registration | InterviewMate AI",
    page_icon="🧠",
    layout="centered"
)

st.title("🧠 InterviewMate AI")
st.header("Create Your Student Account")
st.write("Register to start your AI-powered interview preparation.")

with st.form("student_registration"):

    full_name = st.text_input("Full Name")
    email = st.text_input("Email Address")
    mobile = st.text_input("Mobile Number")

    password = st.text_input("Password", type="password")
    confirm_password = st.text_input("Confirm Password", type="password")

    dob = st.date_input(
    "Date of Birth",
    value=None,
    min_value=date(1950, 1, 1),
    max_value=date.today(),
    format="DD/MM/YYYY"
)

    gender = st.selectbox(
        "Gender",
        ["Select Gender", "Female", "Male", "Other"]
    )

    education = st.selectbox(
        "Education",
        ["Select Education", "B.Sc.", "B.Tech", "BCA",
         "MCA", "M.Sc.", "Other"]
    )

    college = st.text_input("College Name")
    passing_year = st.number_input(
        "Passing Year",
        min_value=2000,
        max_value=2035,
        value=2025
    )

    profile_picture = st.file_uploader(
        "Upload Profile Picture",
        type=["jpg", "jpeg", "png"]
    )

    submitted = st.form_submit_button("Create Account")

    if submitted:

        if not full_name or not email or not password:
            st.error("Please fill in all required fields.")

        elif password != confirm_password:
            st.error("Passwords do not match.")

        elif gender == "Select Gender" or education == "Select Education":
            st.error("Please select your gender and education.")

        else:
            try:
                response = supabase.auth.sign_up({
                    "email": email,
                    "password": password,
                    "options": {
                        "data": {
                            "full_name": full_name
                        }
                    }
                })

                if response.user:
                    user_id = str(response.user.id)

                    profile_data = {
                        "id": user_id,
                        "full_name": full_name,
                        "mobile": mobile or None,
                        "date_of_birth": str(dob) if dob else None,
                        "gender": gender,
                        "education": education,
                        "college_name": college or None,
                        "passing_year": int(passing_year)
                    }

                    supabase.table("profiles").update(
                        profile_data
                    ).eq("id", user_id).execute()

                    st.success(
                        "Account created! Check your email if confirmation is required."
                    )

            except Exception as e:
                st.error(f"Registration failed: {e}")
