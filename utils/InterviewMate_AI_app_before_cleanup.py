import base64
import json
import re
import uuid
from datetime import date
from pathlib import Path

import streamlit as st

from utils.gemini_client import generate_ai_response, evaluate_student_answer
from utils.supabase_client import supabase


# --------------------------------------------------
# PAGE SETTINGS
# --------------------------------------------------
st.set_page_config(
    page_title="InterviewMate AI",
    page_icon="🧠",
    layout="wide"
)


# --------------------------------------------------
# CUSTOM DESIGN
# --------------------------------------------------
st.markdown(
    """
    <style>
    .stApp { background: #10182B; color: white; }
    [data-testid="stSidebar"] { background: #172239; }
    h1, h2, h3, p, label { color: white !important; }
    .metric-card, .topic-card {
        background: #202D46;
        padding: 22px;
        border-radius: 15px;
        border: 1px solid #35415B;
        margin-bottom: 12px;
    }
    .stButton > button {
        background: #8171F8;
        color: white;
        border-radius: 10px;
        width: 100%;
        border: none;
        min-height: 42px;
    }
    .profile-name { font-size: 18px; font-weight: 700; }
    .profile-sub { color: #B8C3D8; font-size: 13px; }
    </style>
    """,
    unsafe_allow_html=True
)


# --------------------------------------------------
# CONSTANTS AND SESSION STATE
# --------------------------------------------------
BUCKET_NAME = "student-avatars"

defaults = {
    "logged_in": False,
    "student_email": "",
    "student_id": "",
    "profile": {},
    "practice_topics": [],
    "selected_topics": [],
    "generated_questions": [],
    "current_question": 0,
    "answer_feedback": {},
    "start_error": False,
    "main_menu": "Dashboard",
    "auth_page": "Login",
    "setting_auto_save": True,
    "setting_sync_startup": True,
    "setting_wifi_only": False,
    "setting_language": "English",
    "setting_cleanup_read": "Never",
    "setting_cleanup_unread": "Never",
    "setting_notifications": True,
    "setting_vibrate": False,
    "setting_flash": False,
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value

# Restore the authenticated Supabase token on every rerun.
if st.session_state.get("supabase_access_token"):
    supabase.postgrest.auth(st.session_state.supabase_access_token)


# --------------------------------------------------
# PROFILE HELPERS
# --------------------------------------------------
def get_profile(user_id):
    response = (
        supabase.table("student_profiles")
        .select("*")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if response.data:
        return response.data[0]
    return None


def save_profile(profile_data):
    user_id = profile_data["user_id"]

    existing = (
        supabase.table("student_profiles")
        .select("user_id")
        .eq("user_id", user_id)
        .execute()
    )

    if existing.data:
        result = (
            supabase.table("student_profiles")
            .update(profile_data)
            .eq("user_id", user_id)
            .execute()
        )
    else:
        result = (
            supabase.table("student_profiles")
            .insert(profile_data)
            .execute()
        )

    return result

def upload_avatar(uploaded_file, user_id):
    if uploaded_file is None:
        return None

    allowed_types = {"image/png", "image/jpeg", "image/webp"}
    if uploaded_file.type not in allowed_types:
        raise ValueError("Please upload a JPG, PNG, or WEBP image.")

    extension = {
        "image/jpeg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
    }[uploaded_file.type]

    file_path = f"{user_id}/avatar.{extension}"
    file_bytes = uploaded_file.getvalue()

    supabase.storage.from_(BUCKET_NAME).upload(
        path=file_path,
        file=file_bytes,
        file_options={
            "content-type": uploaded_file.type,
            "upsert": "true",
        },
    )

    public_url = supabase.storage.from_(BUCKET_NAME).get_public_url(file_path)
    if isinstance(public_url, str):
        return public_url
    if isinstance(public_url, dict):
        return public_url.get("publicUrl") or public_url.get("public_url")
    return str(public_url)


def load_student_profile():
    try:
        profile = get_profile(st.session_state.student_id)
        if profile:
            st.session_state.profile = profile
            return

        # If email confirmation was enabled during signup, profile fields
        # are retained in the Supabase Auth user's metadata.
        auth_user = supabase.auth.get_user().user
        metadata = getattr(auth_user, "user_metadata", {}) or {}

        profile = {
            "user_id": st.session_state.student_id,
            "full_name": metadata.get("full_name", ""),
            "username": metadata.get("username", ""),
            "mobile": metadata.get("mobile", ""),
            "date_of_birth": metadata.get("date_of_birth") or None,
            "gender": metadata.get("gender", ""),
            "education": metadata.get("education", ""),
            "college_name": metadata.get("college_name", ""),
            "passing_year": metadata.get("passing_year") or None,
            "is_public": False,
        }
        save_profile(profile)
        st.session_state.profile = profile
    except Exception as error:
        st.warning(f"Profile could not be loaded: {error}")


def reset_login_state():
    st.session_state.logged_in = False
    st.session_state.student_email = ""
    st.session_state.student_id = ""
    st.session_state.profile = {}
    st.session_state.practice_topics = []
    st.session_state.generated_questions = []
    st.session_state.current_question = 0
    st.session_state.answer_feedback = {}
    st.session_state.main_menu = "Dashboard"
    st.session_state.auth_page = "Login"


# --------------------------------------------------
# AUTHENTICATION: LOGIN AND REGISTRATION
# --------------------------------------------------
if not st.session_state.logged_in:
    st.title("🧠 InterviewMate AI")
    st.caption("Your personal AI-powered interview preparation platform")

    auth_col1, auth_col2 = st.columns([1, 1])

    with auth_col1:
        st.subheader("Welcome to InterviewMate AI")
        st.write("Practice interview questions, improve your answers, and track your progress.")

        if st.session_state.auth_page == "Login":
            st.header("Student Login")
            with st.form("student_login"):
                email = st.text_input("Email Address")
                password = st.text_input("Password", type="password")
                login_submitted = st.form_submit_button("Login")

            if login_submitted:
                if not email.strip() or not password:
                    st.error("Please enter your email and password.")
                else:
                    try:
                        response = supabase.auth.sign_in_with_password(
                            {"email": email.strip(), "password": password}
                        )
                        if response.user and response.session:
                            supabase.postgrest.auth(response.session.access_token)
                            st.session_state.supabase_access_token = response.session.access_token
                            st.session_state.logged_in = True
                            st.session_state.student_email = response.user.email
                            st.session_state.student_id = response.user.id
                            st.session_state.main_menu = "Dashboard"
                            load_student_profile()
                            st.success("Login successful!")
                            st.rerun()
                        else:
                            st.error("Login failed. Please check your details.")
                    except Exception as error:
                        st.error(f"Login failed: {error}")

            if st.button("New student? Create an account"):
                st.session_state.auth_page = "Register"
                st.rerun()

        else:
            st.header("Create Student Account")
            with st.form("student_registration"):
                full_name = st.text_input("Full Name")
                username = st.text_input("Username", placeholder="e.g. sejal_tade03")
                email = st.text_input("Email Address")
                mobile = st.text_input("Mobile Number")
                password = st.text_input("Password", type="password")
                confirm_password = st.text_input("Confirm Password", type="password")
                dob = st.date_input(
                    "Date of Birth",
                    value=date(2003, 1, 1),
                    min_value=date(1950, 1, 1),
                    max_value=date.today(),
                )
                gender = st.selectbox("Gender", ["Select", "Female", "Male", "Other"])
                education = st.selectbox(
                    "Education",
                    ["Select", "10th", "12th", "Diploma", "B.Sc.", "B.Tech", "BCA",
                     "B.Com", "BA", "M.Sc.", "M.Tech", "MCA", "Other"],
                )
                college_name = st.text_input("College Name")
                passing_year = st.number_input(
                    "Passing Year", min_value=2000, max_value=2100,
                    value=date.today().year, step=1
                )
                register_submitted = st.form_submit_button("Create Account")

            st.caption("You can upload your profile photo after logging in.")
            if register_submitted:
                clean_username = username.strip().lower()
                if not all([full_name.strip(), clean_username, email.strip(), mobile.strip(), password]):
                    st.error("Please complete all required fields.")
                elif not re.fullmatch(r"[a-z0-9_.]{3,20}", clean_username):
                    st.error("Username must be 3–20 characters using lowercase letters, numbers, _ or .")
                elif len(password) < 8:
                    st.error("Password must contain at least 8 characters.")
                elif password != confirm_password:
                    st.error("Passwords do not match.")
                elif gender == "Select" or education == "Select":
                    st.error("Please select your gender and education.")
                elif not re.fullmatch(r"[0-9+()\-\s]{8,18}", mobile.strip()):
                    st.error("Please enter a valid mobile number.")
                else:
                    try:
                        signup_response = supabase.auth.sign_up({
                            "email": email.strip(),
                            "password": password,
                            "options": {
                                "data": {
                                    "full_name": full_name.strip(),
                                    "username": clean_username,
                                    "mobile": mobile.strip(),
                                    "date_of_birth": dob.isoformat(),
                                    "gender": gender,
                                    "education": education,
                                    "college_name": college_name.strip(),
                                    "passing_year": int(passing_year),
                                }
                            },
                        })

                        if signup_response.user:
                            st.success(
                                "Account created! If email confirmation is enabled in Supabase, "
                                "verify your email first, then return here and log in."
                            )
                            if signup_response.session:
                                supabase.postgrest.auth(signup_response.session.access_token)
                                st.session_state.supabase_access_token = signup_response.session.access_token
                                st.session_state.logged_in = True
                                st.session_state.student_email = signup_response.user.email
                                st.session_state.student_id = signup_response.user.id
                                load_student_profile()
                                st.session_state.main_menu = "Settings"
                                st.rerun()
                            else:
                                st.info("After confirming your email, log in to finish your profile and upload a photo.")
                        else:
                            st.error("Account creation did not complete. Please try again.")
                    except Exception as error:
                        st.error(f"Registration failed: {error}")

            if st.button("Already have an account? Login"):
                st.session_state.auth_page = "Login"
                st.rerun()

    with auth_col2:
        st.markdown(
            """
            <div style="background:linear-gradient(145deg,#263B63,#202D46);
                        padding:34px;border-radius:22px;margin-top:30px;">
                <h2>Build interview confidence</h2>
                <p>Practice Python, SQL, Machine Learning, Generative AI,
                Data Structures and HR questions.</p>
                <p>Get instant AI feedback and track your learning progress.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.stop()



# TEMPORARY SUPABASE AUTH DIAGNOSTIC
if st.session_state.get("logged_in"):
    st.sidebar.write("AUTH DIAGNOSTIC")
    st.sidebar.write("Student ID:", st.session_state.get("student_id"))
    st.sidebar.write(
        "Access token saved:",
        bool(st.session_state.get("supabase_access_token"))
    )
    try:
        auth_response = supabase.auth.get_user(
            st.session_state.supabase_access_token
        )
        auth_user = auth_response.user
        st.sidebar.write("Supabase Auth User:", auth_user.id if auth_user else "Missing")
        st.sidebar.write(
            "User IDs match:",
            bool(auth_user and auth_user.id == st.session_state.student_id)
        )
        token = st.session_state.get("supabase_access_token", "")
        if token:
            payload_part = token.split(".")[1]
            payload_part += "=" * (-len(payload_part) % 4)
            claims = json.loads(base64.urlsafe_b64decode(payload_part))
            st.sidebar.write("JWT role:", claims.get("role"))
            st.sidebar.write(
                "JWT subject matches:",
                claims.get("sub") == st.session_state.student_id
            )
            st.sidebar.write("JWT audience:", claims.get("aud"))

    except Exception as auth_error:
        st.sidebar.error(f"Auth check failed: {auth_error}")



# TEMPORARY PROFILE INSERT TEST
with st.sidebar.expander("Profile Database Test"):
    if st.button("Test Profile Access"):
        try:
            test_data = {
                "user_id": st.session_state.student_id,
                "full_name": "Temporary Test",
                "is_public": False,
            }
            result = (
                supabase.table("student_profiles")
                .upsert(test_data, on_conflict="user_id")
                .execute()
            )
            st.success("Database accepted the profile request.")
            st.write(result.data)
        except Exception as e:
            st.error(f"Database test failed: {e}")

# Ensure profile is loaded after a successful login.
if not st.session_state.profile:
    load_student_profile()


# --------------------------------------------------
# NAVIGATION CALLBACK
# --------------------------------------------------
def start_practice():
    selected = st.session_state.get("selected_topics", [])
    if selected:
        st.session_state.practice_topics = selected.copy()
        st.session_state.generated_questions = []
        st.session_state.current_question = 0
        st.session_state.answer_feedback = {}
        st.session_state.start_error = False
        st.session_state.pending_page = "Practice"
    else:
        st.session_state.start_error = True


# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------
with st.sidebar:
    st.title("🧠 InterviewMate AI")
    st.caption("AI Interview Learning Platform")
    st.divider()

    profile = st.session_state.profile or {}
    avatar_url = profile.get("avatar_url")
    if avatar_url:
        st.image(avatar_url, width=105)
    else:
        st.markdown(
            "<div style='width:88px;height:88px;border-radius:50%;background:#35415B;"
            "display:flex;align-items:center;justify-content:center;font-size:38px;'>👤</div>",
            unsafe_allow_html=True,
        )

    st.markdown(
        f"**{profile.get('full_name') or 'Student'}**  \n"
        f"<span style='color:#B8C3D8;font-size:12px;'>"
        f"@{profile.get('username') or 'username not set'}</span>",
        unsafe_allow_html=True,
    )
    st.caption(st.session_state.student_email)

    if st.session_state.get("pending_page"):
        st.session_state.main_menu = st.session_state.pop("pending_page")

    page = st.radio(
        "MAIN MENU",
        ["Dashboard", "Practice", "My Progress", "Revision", "My Profile", "Settings"],
        key="main_menu",
    )

    st.divider()
    st.markdown("### Categories")
    first_category_group = [
        "Python", "Machine Learning", "Generative AI", "Data Structures", "HR Questions"
    ]
    second_category_group = [
        "Sales Associate Q&A", "Waiters Q&A", "CS/IT Engineer Q&A",
        "Microprocessor Q&A", "SQL Database Q&A", "C/C++ Q&A",
        "Java Programmer", "Networking Engineer", "Civil Engineer",
        "Mechanical Engineering"
    ]
    with st.expander("Learning & AI", expanded=True):
        for category in first_category_group:
            if st.button(f"📘  {category}", key=f"side_category_{category}", use_container_width=True):
                st.session_state.selected_topics = [category]
                st.session_state.practice_topics = [category]
                st.session_state.generated_questions = []
                st.session_state.current_question = 0
                st.session_state.answer_feedback = {}
                st.session_state.pending_page = "Practice"
                st.rerun()
    with st.expander("Professional & Engineering"):
        for category in second_category_group:
            if st.button(f"🟣  {category}", key=f"side_category_{category}", use_container_width=True):
                st.session_state.selected_topics = [category]
                st.session_state.practice_topics = [category]
                st.session_state.generated_questions = []
                st.session_state.current_question = 0
                st.session_state.answer_feedback = {}
                st.session_state.pending_page = "Practice"
                st.rerun()

    st.divider()
    if st.button("Logout"):
        try:
            supabase.auth.sign_out()
        except Exception:
            pass
        reset_login_state()
        st.rerun()


# --------------------------------------------------
# MY PROFILE
# --------------------------------------------------
if page == "My Profile":
    profile = st.session_state.profile or {}
    st.title("👤 My Profile")
    st.caption("Your student profile and learning identity.")

    photo_col, info_col = st.columns([1, 2])
    with photo_col:
        if profile.get("avatar_url"):
            st.markdown(
                f'<img src="{profile["avatar_url"]}" style="width:170px;height:170px;'
                'border-radius:50%;object-fit:cover;border:4px solid #8171F8;">',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div style="width:170px;height:170px;border-radius:50%;'
                'background:#35415B;display:flex;align-items:center;justify-content:center;'
                'font-size:72px;">👤</div>',
                unsafe_allow_html=True,
            )
    with info_col:
        st.subheader(profile.get("full_name") or "Student")
        st.write(f"@{profile.get('username') or 'username not set'}")
        st.caption(st.session_state.student_email)
        st.write("🌐 Public profile" if profile.get("is_public") else "🔒 Private profile")
        if st.button("✏️ Edit Profile", key="profile_edit_button"):
            st.session_state.pending_page = "Settings"
            st.rerun()

    st.divider()
    st.subheader("Personal Information")
    details = [
        ("Mobile Number", profile.get("mobile")),
        ("Date of Birth", profile.get("date_of_birth")),
        ("Gender", profile.get("gender")),
        ("Education", profile.get("education")),
        ("College Name", profile.get("college_name")),
        ("Passing Year", profile.get("passing_year")),
    ]
    detail_cols = st.columns(2)
    for index, (label, value) in enumerate(details):
        with detail_cols[index % 2]:
            shown_value = value if value not in (None, "") else "Not added"
            st.markdown(
                f'<div class="metric-card"><p style="color:#B8C3D8;">{label}</p>'
                f'<h3>{shown_value}</h3></div>',
                unsafe_allow_html=True,
            )


# --------------------------------------------------
# SETTINGS
# --------------------------------------------------
elif page == "Settings":
    profile = st.session_state.profile or {}
    st.markdown(
        "<div style='background:#050505;color:white;padding:16px 22px;border-radius:10px;'>"
        "<h1 style='color:white;margin:0;'>← &nbsp; Settings</h1></div>",
        unsafe_allow_html=True,
    )
    st.caption("Manage your InterviewMate AI preferences and account.")

    st.markdown("### <span style='color:#20A6D2;'>Synchronization</span>", unsafe_allow_html=True)
    st.toggle("Automatic background sync", key="setting_auto_save", help="Keep your practice activity saved to your account.")
    st.selectbox("Sync interval", ["Every time an answer is submitted", "Every session", "Manual"], key="setting_sync_interval")
    st.toggle("Sync on startup", key="setting_sync_startup")
    st.toggle("Wi-Fi only for downloads", key="setting_wifi_only", help="A preference for future downloadable learning material.")

    st.divider()
    st.markdown("### <span style='color:#20A6D2;'>Display</span>", unsafe_allow_html=True)
    st.selectbox("Display language", ["English", "Hindi", "Marathi"], key="setting_language")
    st.selectbox("Appearance", ["Dark", "Light", "System default"], key="setting_appearance")

    st.divider()
    st.markdown("### <span style='color:#20A6D2;'>Practice History</span>", unsafe_allow_html=True)
    st.selectbox("Auto cleanup completed practice", ["Never", "30 days", "60 days", "90 days"], key="setting_cleanup_read")
    st.selectbox("Auto cleanup unanswered questions", ["Never", "7 days", "30 days", "60 days"], key="setting_cleanup_unread")
    st.caption("Your existing practice records are not deleted by changing these preferences.")

    st.divider()
    st.markdown("### <span style='color:#20A6D2;'>Notifications</span>", unsafe_allow_html=True)
    st.toggle("Notifications", key="setting_notifications", help="Enable in-app notification preferences.")
    st.selectbox("Select notification sound", ["Default", "Soft", "None"], key="setting_ringtone")
    st.toggle("Vibrate", key="setting_vibrate")
    st.toggle("Flash light", key="setting_flash")
    st.caption("These are saved app preferences; browser push notifications and device vibration require a native/mobile app integration.")

    st.divider()
    st.markdown("### <span style='color:#20A6D2;'>Other</span>", unsafe_allow_html=True)
    with st.expander("Feedback"):
        feedback_text = st.text_area("Share your feedback", key="settings_feedback_text")
        if st.button("Submit Feedback", key="submit_settings_feedback"):
            if feedback_text.strip():
                st.success("Thank you! Your feedback is ready. Feedback storage will be connected in a later step.")
            else:
                st.warning("Please enter your feedback first.")
    with st.expander("Privacy Policy"):
        st.write("Your account details, profile, interview questions and answers are stored in your InterviewMate AI account using Supabase. Your profile visibility follows the public/private setting you choose.")
    with st.expander("Reset Data Protection Consent"):
        st.warning("This app does not currently store a separate data-protection consent record. No data will be reset here.")
    with st.expander("About InterviewMate AI"):
        st.write("InterviewMate AI helps students practice interview questions, receive AI-powered feedback and review learning progress.")
        st.caption("Version 1.0")

    st.divider()
    st.subheader("Profile & Privacy")
    with st.form("settings_profile_form"):
        uploaded_photo = st.file_uploader("Change Profile Photo", type=["jpg", "jpeg", "png", "webp"])
        edit_name = st.text_input("Full Name", value=profile.get("full_name") or "")
        edit_username = st.text_input("Username", value=profile.get("username") or "")
        st.text_input("Email Address", value=st.session_state.student_email, disabled=True)
        edit_mobile = st.text_input("Mobile Number", value=profile.get("mobile") or "")
        gender_options = ["Female", "Male", "Other"]
        edit_gender = st.selectbox("Gender", gender_options, index=gender_options.index(profile.get("gender")) if profile.get("gender") in gender_options else 0)
        edit_education = st.text_input("Education", value=profile.get("education") or "")
        edit_college = st.text_input("College Name", value=profile.get("college_name") or "")
        try:
            edit_year_default = int(profile.get("passing_year") or date.today().year)
        except (TypeError, ValueError):
            edit_year_default = date.today().year
        edit_year = st.number_input("Passing Year", min_value=2000, max_value=2100, value=edit_year_default, step=1)
        try:
            dob_default = date.fromisoformat(str(profile.get("date_of_birth"))[:10])
        except (TypeError, ValueError):
            dob_default = date(2003, 1, 1)
        edit_dob = st.date_input("Date of Birth", value=dob_default, max_value=date.today())
        make_public = st.toggle("Make my profile public", value=bool(profile.get("is_public", False)), key="settings_profile_public")
        save_profile_clicked = st.form_submit_button("Save Profile Changes")

    if save_profile_clicked:
        clean_username = edit_username.strip().lower()
        if not edit_name.strip() or not clean_username:
            st.error("Full name and username are required.")
        elif not re.fullmatch(r"[a-z0-9_.]{3,20}", clean_username):
            st.error("Username must be 3–20 characters using lowercase letters, numbers, _ or .")
        else:
            try:
                with st.spinner("Saving your profile..."):
                    avatar_url_to_save = profile.get("avatar_url")
                    if uploaded_photo is not None:
                        avatar_url_to_save = upload_avatar(uploaded_photo, st.session_state.student_id)
                    profile_data = {
                        "user_id": st.session_state.student_id,
                        "full_name": edit_name.strip(),
                        "username": clean_username,
                        "mobile": edit_mobile.strip(),
                        "gender": edit_gender,
                        "education": edit_education.strip(),
                        "college_name": edit_college.strip(),
                        "passing_year": int(edit_year),
                        "date_of_birth": edit_dob.isoformat(),
                        "avatar_url": avatar_url_to_save,
                        "is_public": make_public,
                        "updated_at": date.today().isoformat(),
                    }
                    save_profile(profile_data)
                    st.session_state.profile = profile_data
                st.success("Your profile has been saved!")
                st.rerun()
            except Exception as error:
                st.error(f"Could not save your profile: {error}")

    st.divider()
    st.subheader("Account Security")
    with st.form("change_password_form"):
        new_password = st.text_input("New Password", type="password")
        confirm_new_password = st.text_input("Confirm New Password", type="password")
        change_password_clicked = st.form_submit_button("Update Password")
    if change_password_clicked:
        if len(new_password) < 8:
            st.error("Password must contain at least 8 characters.")
        elif new_password != confirm_new_password:
            st.error("Passwords do not match.")
        else:
            try:
                supabase.auth.update_user({"password": new_password})
                st.success("Password updated successfully.")
            except Exception as error:
                st.error(f"Could not update password: {error}")

    if st.button("Log Out", key="settings_logout_button"):
        try:
            supabase.auth.sign_out()
        except Exception:
            pass
        reset_login_state()
        st.rerun()


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------
elif page == "Dashboard":
    profile = st.session_state.profile or {}
    display_name = profile.get("full_name") or "Student"
    st.title(f"Welcome Back, {display_name}! 👋")
    st.write("Improve your interview skills with AI practice.")
    st.divider()
    st.subheader("📊 Your Learning Overview")

    try:
        answer_response = (
            supabase.table("student_answers")
            .select("id", count="exact")
            .eq("student_id", st.session_state.student_id)
            .execute()
        )
        practiced_count = answer_response.count or 0
    except Exception:
        practiced_count = 0

    try:
        question_response = (
            supabase.table("question_history")
            .select("id", count="exact")
            .eq("student_id", st.session_state.student_id)
            .execute()
        )
        question_count = question_response.count or 0
    except Exception:
        question_count = 0

    columns = st.columns(4)
    metrics = [
        (str(question_count), "Questions Generated"),
        (str(practiced_count), "Answers Evaluated"),
        ("AI", "Instant Feedback"),
        ("15", "Practice Categories"),
    ]
    for col, (value, label) in zip(columns, metrics):
        with col:
            st.markdown(
                f'<div class="metric-card"><h2>{value}</h2><p>{label}</p></div>',
                unsafe_allow_html=True,
            )

    st.divider()
    st.subheader("📚 Choose Your Interview Topics")
    st.markdown("### Learning & AI Categories")
    first_topics = [
        ("🐍", "Python"),
        ("🤖", "Machine Learning"),
        ("✨", "Generative AI"),
        ("🌳", "Data Structures"),
        ("👔", "HR Questions"),
    ]
    st.markdown("### Professional & Engineering Categories")
    second_topics = [
        ("🛍️", "Sales Associate Q&A"),
        ("🍽️", "Waiters Q&A"),
        ("💻", "CS/IT Engineer Q&A"),
        ("🔌", "Microprocessor Q&A"),
        ("🗄️", "SQL Database Q&A"),
        ("⚙️", "C/C++ Q&A"),
        ("☕", "Java Programmer"),
        ("🌐", "Networking Engineer"),
        ("🏗️", "Civil Engineer"),
        ("🛠️", "Mechanical Engineering"),
    ]
    selected_topics = []
    for group_topics in (first_topics, second_topics):
        for row_start in range(0, len(group_topics), 2):
            cols = st.columns(2)
            for col, (emoji, name) in zip(cols, group_topics[row_start:row_start + 2]):
                with col:
                    st.markdown(
                        f'<div class="topic-card"><h2>{emoji}</h2><h3>{name}</h3>'
                        '<p>Practice interview questions</p></div>',
                        unsafe_allow_html=True,
                    )
                    if st.checkbox(
                        f"Select {name}",
                        value=name in st.session_state.selected_topics,
                        key=f"topic_{name}",
                    ):
                        selected_topics.append(name)
    st.session_state.selected_topics = selected_topics
    st.divider()
    st.button("🚀 Start Interview Practice", on_click=start_practice)
    if st.session_state.start_error:
        st.warning("Please select at least one topic.")


# --------------------------------------------------
# PRACTICE
# --------------------------------------------------
elif page == "Practice":
    st.title("📝 Interview Practice")
    st.write("Answer each question and receive instant AI feedback.")
    topics = st.session_state.practice_topics
    student_id = st.session_state.student_id

    if not topics:
        st.warning("Please select topics from the Dashboard first.")
    else:
        st.write("Your selected topics:", ", ".join(topics))

        if st.button("🚀 Generate 5 New Questions"):
            try:
                history_response = (
                    supabase.table("question_history")
                    .select("question")
                    .eq("student_id", student_id)
                    .execute()
                )
                history = history_response.data or []
                previous_questions = [
                    row.get("question", "") for row in history if row.get("question")
                ]

                prompt = f"""
You are an expert technical interviewer.
Generate exactly 5 NEW interview questions for a student.
Selected topics: {topics}
Previously asked questions for this student:
{json.dumps(previous_questions, ensure_ascii=False)}
Rules:
1. Generate exactly 5 questions.
2. Use only the selected topics.
3. Do not repeat or closely rephrase any previous question.
4. Cover different concepts.
5. Use beginner and intermediate difficulty.
6. Keep questions clear and suitable for a fresher.
7. Return ONLY a valid JSON array, with no markdown fences.
Required format:
[
  {{"topic": "Generative AI", "question": "What is Generative AI?"}}
]
"""
                with st.spinner("Generating your 5 questions..."):
                    result = generate_ai_response(prompt).strip()
                    if result.startswith("```"):
                        result = re.sub(r"^```(?:json)?\s*", "", result)
                        result = re.sub(r"\s*```$", "", result)
                    questions = json.loads(result)

                    if not isinstance(questions, list) or len(questions) != 5:
                        raise ValueError("AI did not return exactly 5 questions.")

                    allowed_topics = set(topics)
                    for item in questions:
                        if not isinstance(item, dict):
                            raise ValueError("AI returned an invalid question format.")
                        topic_name = item.get("topic", "").strip()
                        question_text = item.get("question", "").strip()
                        if not topic_name or not question_text:
                            raise ValueError("A question is missing its topic or text.")
                        if topic_name not in allowed_topics:
                            raise ValueError(f"AI returned an unselected topic: {topic_name}")

                    for item in questions:
                        supabase.table("question_history").insert({
                            "student_id": student_id,
                            "topic": item["topic"],
                            "question": item["question"],
                            "difficulty": "Easy",
                        }).execute()

                st.session_state.generated_questions = questions
                st.session_state.current_question = 0
                st.session_state.answer_feedback = {}
                st.success("5 new questions generated!")
                st.rerun()
            except Exception as error:
                st.error(f"Question generation failed: {error}")

        questions = st.session_state.generated_questions
        if questions:
            total = len(questions)
            current = st.session_state.current_question
            if current < total:
                item = questions[current]
                st.progress((current + 1) / total)
                st.caption(f"Question {current + 1} of {total}")
                st.subheader(item["topic"])
                st.markdown(f"### {item['question']}")

                answer = st.text_area(
                    "✍️ Type your answer here:",
                    key=f"answer_{current}",
                    height=150,
                    placeholder="Write your interview answer...",
                )

                if st.button("🤖 Evaluate My Answer", key=f"evaluate_{current}"):
                    if not answer.strip():
                        st.warning("Please write your answer first.")
                    else:
                        try:
                            with st.spinner("AI is evaluating your answer..."):
                                feedback = evaluate_student_answer(
                                    item["topic"], item["question"], answer.strip()
                                )
                                supabase.table("student_answers").insert({
                                    "student_id": student_id,
                                    "topic": item["topic"],
                                    "question": item["question"],
                                    "student_answer": answer.strip(),
                                    "ai_feedback": feedback,
                                }).execute()
                            st.session_state.answer_feedback[current] = feedback
                            st.success("Your answer and AI feedback have been saved!")
                            st.rerun()
                        except Exception as error:
                            st.error(f"Evaluation failed: {error}")

                if current in st.session_state.answer_feedback:
                    st.divider()
                    st.subheader("📊 AI Evaluation")
                    st.markdown(st.session_state.answer_feedback[current])
                    if current < total - 1:
                        if st.button("➡️ Next Question", key=f"next_{current}"):
                            st.session_state.current_question += 1
                            st.rerun()
                    else:
                        st.success("🎉 You completed all 5 questions!")
                        if st.button("🔄 Start New Practice"):
                            st.session_state.generated_questions = []
                            st.session_state.current_question = 0
                            st.session_state.answer_feedback = {}
                            st.rerun()
        else:
            st.info("Click 'Generate 5 New Questions' to begin your practice session.")


# --------------------------------------------------
# MY PROGRESS
# --------------------------------------------------
elif page == "My Progress":
    st.title("📊 My Learning Progress")
    try:
        response = (
            supabase.table("student_answers")
            .select("topic, question, student_answer, ai_feedback, created_at")
            .eq("student_id", st.session_state.student_id)
            .order("created_at", desc=True)
            .execute()
        )
        answers = response.data or []
        if not answers:
            st.info("You have not evaluated any answers yet.")
        else:
            st.metric("Total Answers Evaluated", len(answers))
            topic_counts = {}
            for row in answers:
                topic = row.get("topic", "Other")
                topic_counts[topic] = topic_counts.get(topic, 0) + 1
            st.subheader("Practice by Topic")
            for topic, count in topic_counts.items():
                st.write(f"**{topic}:** {count} answers")
            st.divider()
            st.subheader("Recent Practice")
            for row in answers:
                with st.expander(f"{row.get('topic', 'Topic')} — {row.get('question', '')}"):
                    st.write("**Your answer:**")
                    st.write(row.get("student_answer", ""))
                    st.write("**AI feedback:**")
                    st.markdown(row.get("ai_feedback", ""))
    except Exception as error:
        st.error(f"Could not load your progress: {error}")


# --------------------------------------------------
# REVISION
# --------------------------------------------------
elif page == "Revision":
    st.title("🔄 Revision Questions")
    st.write("Review questions you have already attempted.")
    try:
        response = (
            supabase.table("student_answers")
            .select("topic, question, student_answer, ai_feedback, created_at")
            .eq("student_id", st.session_state.student_id)
            .order("created_at", desc=True)
            .execute()
        )
        revision_rows = response.data or []
        if not revision_rows:
            st.info("Your attempted questions will appear here after you evaluate answers.")
        else:
            for row in revision_rows:
                with st.expander(f"{row.get('topic', 'Topic')} — {row.get('question', '')}"):
                    st.write("**Question:**")
                    st.write(row.get("question", ""))
                    st.write("**Your previous answer:**")
                    st.write(row.get("student_answer", ""))
                    st.write("**AI feedback:**")
                    st.markdown(row.get("ai_feedback", ""))
    except Exception as error:
        st.error(f"Could not load revision questions: {error}")
