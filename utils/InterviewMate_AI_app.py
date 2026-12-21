
def app_translate(key):
    language = st.session_state.get("setting_language", "English")
    dictionaries = [
        globals().get("TRANSLATIONS", {}),
        globals().get("AUTH_TRANSLATIONS", {}),
    ]
    for dictionary in dictionaries:
        selected = dictionary.get(language, {})
        if key in selected:
            return selected[key]
    return key

import json
import re
import uuid
from datetime import date
from pathlib import Path
import sys

# Add project root to Python import path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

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
    .stApp {
        background: #F7F8FC;
        color: #20263A;
    }
    [data-testid="stSidebar"] {
        background: #FFFFFF;
        border-right: 1px solid #E8EAF2;
    }
    h1, h2, h3, h4, p, label, span {
        color: #20263A;
    }
    .metric-card, .topic-card {
        background: #FFFFFF;
        padding: 22px;
        border-radius: 15px;
        border: 1px solid #E8EAF2;
        margin-bottom: 12px;
        box-shadow: 0 3px 12px rgba(30, 40, 80, 0.04);
    }
    .stButton > button {
        background: #EAF4FF !important;
        color: #263B53 !important;
        border-radius: 9px !important;
        width: 100%;
        border: 1px solid #D5E8FA !important;
        min-height: 42px;
    }
    .stButton > button:hover {
        background: #D6EAFF !important;
        color: #263B53 !important;
        border-color: #AFCFEF !important;
    }
    .profile-name { font-size: 18px; font-weight: 700; }
    .profile-sub { color: #667085; font-size: 13px; }
    [data-testid="stHeader"] {
        background: #FFFFFF;
    }
    [data-testid="stAppViewContainer"] {
        background: #F7F8FC;
    }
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
    "setting_sync_interval": "Every time an answer is submitted",
    "setting_appearance": "Light",
    "setting_ringtone": "Default",
    "setting_sync_startup": True,
    "setting_wifi_only": False,
    "setting_language": "English",
    "setting_cleanup_read": "Never",
    "setting_cleanup_unread": "Never",
    "setting_notifications": True,
    "setting_vibrate": False,
    "setting_flash": False,
    "recovery_mode": False,
    "recovery_email": "",
    "recovery_error": "",
    "recovery_code_processed": False,
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# --------------------------------------------------
# DYNAMIC LIGHT / DARK THEME
# --------------------------------------------------
if st.session_state.get("setting_appearance", "Light") == "Dark":
    theme_css = """
    <style>
    .stApp, [data-testid="stAppViewContainer"] {
        background: #EAF4FF !important;
        color: #263B53 !important;
    }
    [data-testid="stSidebar"] {
        background: #DCEEFF !important;
    }
    [data-testid="stHeader"] {
        background: #EAF4FF !important;
    }
    h1, h2, h3, h4, p, label, span {
        color: #FFFFFF;
    }
    .metric-card, .topic-card {
        background: #DCEEFF;
        border: 1px solid #B8D8F5;
    }
    </style>
    """
else:
    theme_css = """
    <style>
    .stApp, [data-testid="stAppViewContainer"] {
        background: #F7F8FC !important;
        color: #20263A !important;
    }
    [data-testid="stSidebar"] {
        background: #FFFFFF !important;
    }
    [data-testid="stHeader"] {
        background: #FFFFFF !important;
    }
    h1, h2, h3, h4, p, label, span {
        color: #20263A;
    }
    .metric-card, .topic-card {
        background: #FFFFFF;
        border: 1px solid #E8EAF2;
    }
    </style>
    """

st.markdown(theme_css, unsafe_allow_html=True)

st.markdown("""/* PROFESSIONAL TOPIC CARDS */

<style>
/* PROFESSIONAL TOPIC CARDS */
.topic-card {
    background: linear-gradient(145deg, #FFFFFF, #F5F9FF) !important;
    border: 1px solid #DCE9F7 !important;
    border-radius: 16px !important;
    padding: 20px 18px !important;
    min-height: 135px;
    margin-bottom: 5px !important;
    box-shadow: 0 4px 14px rgba(40, 80, 130, 0.06) !important;
    transition: all 0.2s ease;
}
.topic-card:hover {
    border-color: #91BDEB !important;
    box-shadow: 0 7px 20px rgba(40, 100, 170, 0.12) !important;
    transform: translateY(-2px);
}
.topic-card .topic-icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 42px;
    height: 42px;
    border-radius: 12px;
    background: #E8F2FF;
    color: #2866A5;
    font-size: 14px;
    font-weight: 700;
    letter-spacing: 0.5px;
    margin-bottom: 12px;
}
.topic-card h3 {
    color: #243B53 !important;
    font-size: 17px !important;
    font-weight: 650 !important;
    margin: 0 0 6px 0 !important;
}
.topic-card p {
    color: #718096 !important;
    font-size: 13px !important;
    margin: 0 !important;
}
</style>
""", unsafe_allow_html=True)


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


# --------------------------------------------------
# STUDENT SETTINGS HELPERS
# --------------------------------------------------
def get_student_settings(user_id):
    response = (
        supabase.table("student_settings")
        .select("*")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    return response.data[0] if response.data else None


def save_student_settings(settings_data):
    return (
        supabase.table("student_settings")
        .upsert(settings_data, on_conflict="user_id")
        .execute()
    )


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
        st.warning(f"{app_translate('Profile could not be loaded:')} {error}")


def load_student_settings():
    try:
        settings = get_student_settings(st.session_state.student_id)

        if not settings:
            st.session_state["settings_loaded_for_user"] = st.session_state.student_id
            return

        setting_map = {
            "auto_save": "setting_auto_save",
            "sync_interval": "setting_sync_interval",
            "sync_startup": "setting_sync_startup",
            "wifi_only": "setting_wifi_only",
            "language": "setting_language",
            "appearance": "setting_appearance",
            "cleanup_read": "setting_cleanup_read",
            "cleanup_unread": "setting_cleanup_unread",
            "notifications": "setting_notifications",
            "ringtone": "setting_ringtone",
            "vibrate": "setting_vibrate",
            "flash": "setting_flash",
        }

        for database_key, session_key in setting_map.items():
            if settings.get(database_key) is not None:
                st.session_state[session_key] = settings[database_key]

        st.session_state["settings_loaded_for_user"] = st.session_state.student_id

    except Exception as error:
        st.warning(f"{app_translate('Settings could not be loaded:')} {error}")


def reset_login_state():
    st.session_state.logged_in = False
    st.session_state.student_email = ""
    st.session_state.student_id = ""
    st.session_state["settings_loaded_for_user"] = ""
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

# AUTHENTICATION PAGE TRANSLATIONS
AUTH_TRANSLATIONS = {
    "English": {
        "tagline": "Your personal AI-powered interview preparation platform",
        "welcome": "Welcome to InterviewMate AI",
        "intro": "Practice interview questions, improve your answers, and track your progress.",
        "login": "Student Login",
        "email": "Email Address",
        "password": "Password",
        "login_button": "Login",
        "enter_credentials": "Please enter your email and password.",
        "login_success": "Login successful!",
        "login_failed_details": "Login failed. Please check your details.",
        "create_link": "New student? Create an account",
        "register": "Create Student Account",
        "full_name": "Full Name",
        "username": "Username",
        "mobile": "Mobile Number",
        "confirm_password": "Confirm Password",
        "dob": "Date of Birth",
        "gender": "Gender",
        "education": "Education",
        "college": "College Name",
        "passing_year": "Passing Year",
        "create_button": "Create Account",
        "photo_note": "You can upload your profile photo after logging in.",
        "required": "Please complete all required fields.",
        "username_error": "Username must be 3–20 characters using lowercase letters, numbers, _ or .",
        "password_error": "Password must contain at least 8 characters.",
        "password_match": "Passwords do not match.",
        "select_error": "Please select your gender and education.",
        "mobile_error": "Please enter a valid mobile number.",
        "account_created": "Account created! If email confirmation is enabled in Supabase, verify your email first, then return here and log in.",
        "confirm_note": "After confirming your email, log in to finish your profile and upload a photo.",
        "creation_failed": "Account creation did not complete. Please try again.",
        "registration_failed": "Registration failed:",
        "back_login": "Already have an account? Login",
        "build_confidence": "Build interview confidence",
        "topics": "Practice Python, SQL, Machine Learning, Generative AI, Data Structures and HR questions.",
        "feedback": "Get instant AI feedback and track your learning progress.",
        "select": "Select",
        "female": "Female",
        "male": "Male",
        "other": "Other",
        'Profile could not be loaded:': 'Profile could not be loaded:',
        'Settings could not be loaded:': 'Settings could not be loaded:',
        'AI Interview Learning Platform': 'AI Interview Learning Platform',
        'Student': 'Student',
        'This app does not currently store a separate data-protection consent record. No data will be reset here.': 'This app does not currently store a separate data-protection consent record. No data will be reset here.',
        'Version 1.0': 'Version 1.0',
        'Please select at least one topic.': 'Please select at least one topic.',
        'Evaluation failed:': 'Evaluation failed:',
        "Start Interview Practice": 'Start Interview Practice',
    },
    "Hindi": {
        "tagline": "आपका व्यक्तिगत AI-संचालित इंटरव्यू तैयारी प्लेटफॉर्म",
        "welcome": "InterviewMate AI में आपका स्वागत है",
        "intro": "इंटरव्यू प्रश्नों का अभ्यास करें, अपने उत्तर सुधारें और अपनी प्रगति देखें।",
        "login": "स्टूडेंट लॉगिन",
        "email": "ईमेल पता",
        "password": "पासवर्ड",
        "login_button": "लॉगिन",
        "enter_credentials": "कृपया अपना ईमेल और पासवर्ड दर्ज करें।",
        "login_success": "लॉगिन सफल रहा!",
        "login_failed_details": "लॉगिन विफल हुआ। कृपया अपनी जानकारी जाँचें।",
        "create_link": "नए विद्यार्थी हैं? अकाउंट बनाएँ",
        "register": "स्टूडेंट अकाउंट बनाएँ",
        "full_name": "पूरा नाम",
        "username": "यूज़रनेम",
        "mobile": "मोबाइल नंबर",
        "confirm_password": "पासवर्ड की पुष्टि करें",
        "dob": "जन्म तिथि",
        "gender": "लिंग",
        "education": "शिक्षा",
        "college": "कॉलेज का नाम",
        "passing_year": "उत्तीर्ण वर्ष",
        "create_button": "अकाउंट बनाएँ",
        "photo_note": "लॉगिन करने के बाद आप अपनी प्रोफ़ाइल फोटो अपलोड कर सकते हैं।",
        "required": "कृपया सभी आवश्यक फ़ील्ड भरें।",
        "username_error": "यूज़रनेम 3–20 अक्षरों का होना चाहिए और इसमें छोटे अक्षर, अंक, _ या . हो सकते हैं।",
        "password_error": "पासवर्ड कम से कम 8 अक्षरों का होना चाहिए।",
        "password_match": "दोनों पासवर्ड मेल नहीं खाते।",
        "select_error": "कृपया अपना लिंग और शिक्षा चुनें।",
        "mobile_error": "कृपया सही मोबाइल नंबर दर्ज करें।",
        "account_created": "अकाउंट बन गया! यदि Supabase में ईमेल पुष्टि चालू है, तो पहले अपना ईमेल सत्यापित करें और फिर लॉगिन करें।",
        "confirm_note": "ईमेल सत्यापित करने के बाद लॉगिन करके अपनी प्रोफ़ाइल पूरी करें और फोटो अपलोड करें।",
        "creation_failed": "अकाउंट नहीं बन पाया। कृपया दोबारा प्रयास करें।",
        "registration_failed": "रजिस्ट्रेशन विफल हुआ:",
        "back_login": "पहले से अकाउंट है? लॉगिन करें",
        "build_confidence": "इंटरव्यू का आत्मविश्वास बढ़ाएँ",
        "topics": "Python, SQL, Machine Learning, Generative AI, Data Structures और HR प्रश्नों का अभ्यास करें।",
        "feedback": "तुरंत AI सुझाव पाएँ और अपनी सीखने की प्रगति देखें।",
        "select": "चुनें",
        "female": "महिला",
        "male": "पुरुष",
        "other": "अन्य",
        'Profile could not be loaded:': 'प्रोफ़ाइल लोड नहीं हो सकी:',
        'Settings could not be loaded:': 'सेटिंग्स लोड नहीं हो सकीं:',
        'AI Interview Learning Platform': 'AI इंटरव्यू लर्निंग प्लेटफॉर्म',
        'Student': 'विद्यार्थी',
        'This app does not currently store a separate data-protection consent record. No data will be reset here.': 'यह ऐप अभी अलग डेटा-सुरक्षा सहमति रिकॉर्ड संग्रहीत नहीं करता है। यहाँ कोई डेटा रीसेट नहीं किया जाएगा।',
        'Version 1.0': 'संस्करण 1.0',
        'Please select at least one topic.': 'कृपया कम से कम एक विषय चुनें।',
        'Evaluation failed:': 'मूल्यांकन विफल हुआ:',
        "Start Interview Practice": 'इंटरव्यू अभ्यास शुरू करें',
    },
    "Marathi": {
        "tagline": "तुमचे वैयक्तिक AI-आधारित मुलाखत तयारी प्लॅटफॉर्म",
        "welcome": "InterviewMate AI मध्ये तुमचे स्वागत आहे",
        "intro": "मुलाखतीच्या प्रश्नांचा सराव करा, उत्तरे सुधारा आणि प्रगती पाहा.",
        "login": "विद्यार्थी लॉगिन",
        "email": "ईमेल पत्ता",
        "password": "पासवर्ड",
        "login_button": "लॉगिन",
        "enter_credentials": "कृपया तुमचा ईमेल आणि पासवर्ड टाका.",
        "login_success": "लॉगिन यशस्वी झाले!",
        "login_failed_details": "लॉगिन अयशस्वी झाले. कृपया माहिती तपासा.",
        "create_link": "नवीन विद्यार्थी आहात? खाते तयार करा",
        "register": "विद्यार्थी खाते तयार करा",
        "full_name": "पूर्ण नाव",
        "username": "वापरकर्तानाव",
        "mobile": "मोबाइल नंबर",
        "confirm_password": "पासवर्डची पुष्टी करा",
        "dob": "जन्मतारीख",
        "gender": "लिंग",
        "education": "शिक्षण",
        "college": "महाविद्यालयाचे नाव",
        "passing_year": "उत्तीर्ण वर्ष",
        "create_button": "खाते तयार करा",
        "photo_note": "लॉगिन केल्यानंतर तुम्ही तुमचा प्रोफाइल फोटो अपलोड करू शकता.",
        "required": "कृपया सर्व आवश्यक माहिती भरा.",
        "username_error": "वापरकर्तानाव 3–20 अक्षरांचे असावे. त्यात लहान अक्षरे, अंक, _ किंवा . वापरू शकता.",
        "password_error": "पासवर्डमध्ये किमान 8 अक्षरे असणे आवश्यक आहे.",
        "password_match": "दोन्ही पासवर्ड जुळत नाहीत.",
        "select_error": "कृपया तुमचे लिंग आणि शिक्षण निवडा.",
        "mobile_error": "कृपया वैध मोबाइल नंबर टाका.",
        "account_created": "खाते तयार झाले! Supabase मध्ये ईमेल पुष्टी सुरू असल्यास, आधी ईमेल सत्यापित करा आणि नंतर लॉगिन करा.",
        "confirm_note": "ईमेल सत्यापित केल्यानंतर लॉगिन करून प्रोफाइल पूर्ण करा आणि फोटो अपलोड करा.",
        "creation_failed": "खाते तयार झाले नाही. कृपया पुन्हा प्रयत्न करा.",
        "registration_failed": "नोंदणी अयशस्वी झाली:",
        "back_login": "आधीच खाते आहे? लॉगिन करा",
        "build_confidence": "मुलाखतीचा आत्मविश्वास वाढवा",
        "topics": "Python, SQL, Machine Learning, Generative AI, Data Structures आणि HR प्रश्नांचा सराव करा.",
        "feedback": "त्वरित AI अभिप्राय मिळवा आणि तुमच्या प्रगतीचा मागोवा घ्या.",
        "select": "निवडा",
        "female": "स्त्री",
        "male": "पुरुष",
        "other": "इतर",
        'Profile could not be loaded:': 'प्रोफाइल लोड करता आले नाही:',
        'Settings could not be loaded:': 'सेटिंग्ज लोड करता आल्या नाहीत:',
        'AI Interview Learning Platform': 'AI मुलाखत शिक्षण प्लॅटफॉर्म',
        'Student': 'विद्यार्थी',
        'This app does not currently store a separate data-protection consent record. No data will be reset here.': 'हे अॅप सध्या स्वतंत्र डेटा-संरक्षण संमती नोंद साठवत नाही. येथे कोणताही डेटा रीसेट केला जाणार नाही.',
        'Version 1.0': 'आवृत्ती 1.0',
        'Please select at least one topic.': 'कृपया किमान एक विषय निवडा.',
        'Evaluation failed:': 'मूल्यांकन अयशस्वी झाले:',
        "Start Interview Practice": 'मुलाखत सराव सुरू करा',
    },
}

auth_language = st.session_state.get("setting_language", "English")
AUTH_T = AUTH_TRANSLATIONS.get(auth_language, AUTH_TRANSLATIONS["English"])

def auth_option_label(value):
    labels = {
        "Select": AUTH_T["select"],
        "Female": AUTH_T["female"],
        "Male": AUTH_T["male"],
        "Other": AUTH_T["other"],
    }
    return labels.get(value, value)


if (
    not st.session_state.logged_in
    and (
        st.query_params.get("token_hash")
        or st.query_params.get("code")
    )
    and not st.session_state.recovery_code_processed
):
    try:
        recovery_token_hash = st.query_params.get("token_hash")
        recovery_type = st.query_params.get("type")

        if recovery_token_hash and recovery_type == "recovery":
            recovery_response = supabase.auth.verify_otp({
                "token_hash": recovery_token_hash,
                "type": "recovery"
            })
        elif st.query_params.get("code"):
            recovery_response = supabase.auth.exchange_code_for_session({
                "auth_code": st.query_params.get("code")
            })
        else:
            raise ValueError("Invalid password recovery link.")

        if recovery_response.session:
            st.session_state.recovery_mode = True
            st.session_state.recovery_email = (
                recovery_response.user.email
                if recovery_response.user else ""
            )
            st.session_state.auth_page = "Reset Password"
        else:
            st.session_state.recovery_error = (
                "Could not verify reset link. Please request a new link."
            )

    except Exception as error:
        st.session_state.recovery_error = (
            f"Recovery verification failed: {type(error).__name__}: {error}"
        )

    st.session_state.recovery_code_processed = True
    st.query_params.clear()
    st.rerun()

if st.session_state.get("recovery_error"):
    st.error(st.session_state.recovery_error)

if not st.session_state.logged_in:
    st.title("InterviewMate AI")
    st.caption(AUTH_T["tagline"])

    auth_col1, auth_col2 = st.columns([1, 1])

    with auth_col1:
        st.subheader(AUTH_T["welcome"])
        st.write(AUTH_T["intro"])

        if st.session_state.auth_page == "Login":
            st.header(AUTH_T["login"])
            with st.form("student_login"):
                email = st.text_input(AUTH_T["email"])
                password = st.text_input(AUTH_T["password"], type="password")
                login_submitted = st.form_submit_button(AUTH_T["login_button"])

            if st.button("Forgot Password?", key="forgot_password_link"):
                st.session_state.auth_page = "Forgot Password"
                st.rerun()

            if login_submitted:
                if not email.strip() or not password:
                    st.error(AUTH_T["enter_credentials"])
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
                            load_student_settings()
                            st.success(AUTH_T["login_success"])
                            st.rerun()
                        else:
                            st.error(AUTH_T["login_failed_details"])
                    except Exception as error:
                        st.error(f"{AUTH_T['login_failed_details']} {error}")

            with st.container(key="create_account_box"):
                if st.button(
                    "New student? Create an account",
                    type="secondary",
                    use_container_width=True,
                    key="create_account_button"
                ):
                    st.session_state.auth_page = "Register"
                    st.rerun()

        elif st.session_state.auth_page == "Forgot Password":
            st.header("Reset Your Password")
            st.write("Enter your registered email address.")

            with st.form("forgot_password_form"):
                reset_email = st.text_input("Registered Email Address")
                reset_submitted = st.form_submit_button("Send Reset Link")

            if reset_submitted:
                if not reset_email.strip():
                    st.error("Please enter your registered email address.")
                else:
                    try:
                        supabase.auth.reset_password_for_email(
                            reset_email.strip(),
                            options={
                                "redirect_to": "https://interviewmate-ai-kcspf7m4pz2bednysosaz3.streamlit.app/"
                            }
                        )
                        st.success(
                            "If an account exists for this email, a reset link has been sent. Please check your inbox."
                        )
                    except Exception as error:
                        st.error(f"Could not send reset email: {error}")

            if st.button("Back to Login", key="forgot_back_login"):
                st.session_state.auth_page = "Login"
                st.rerun()

        elif st.session_state.auth_page == "Reset Password":
            st.header("Create New Password")

            with st.form("recovery_password_form"):
                recovery_password = st.text_input("New Password", type="password")
                recovery_confirm = st.text_input("Confirm New Password", type="password")
                recovery_submitted = st.form_submit_button("Update Password")

            if recovery_submitted:
                if len(recovery_password) < 8:
                    st.error("Password must contain at least 8 characters.")
                elif recovery_password != recovery_confirm:
                    st.error("Passwords do not match.")
                else:
                    try:
                        supabase.auth.update_user({"password": recovery_password})
                        supabase.auth.sign_out()

                        st.session_state.auth_page = "Login"
                        st.session_state.recovery_mode = False
                        st.session_state.recovery_email = ""
                        st.session_state.recovery_error = ""
                        st.session_state.recovery_code_processed = False
                        st.query_params.clear()

                        st.success(
                            "Password updated successfully! Please log in with your new password."
                        )
                        st.rerun()
                    except Exception as error:
                        st.error(f"Could not update password: {error}")

        else:
            st.header(AUTH_T["register"])
            with st.form("student_registration"):
                full_name = st.text_input(AUTH_T["full_name"])
                username = st.text_input(AUTH_T["username"], placeholder="e.g. sejal_tade03")
                email = st.text_input(AUTH_T["email"])
                mobile = st.text_input(AUTH_T["mobile"])
                password = st.text_input(AUTH_T["password"], type="password")
                confirm_password = st.text_input(AUTH_T["confirm_password"], type="password")
                dob = st.date_input(
                    "Date of Birth",
                    value=date(2003, 1, 1),
                    min_value=date(1950, 1, 1),
                    max_value=date.today(),
                )
                gender = st.selectbox(AUTH_T["gender"], ["Select", "Female", "Male", "Other"], format_func=auth_option_label)
                education = st.selectbox(
                    "Education",
                    ["Select", "10th", "12th", "Diploma", "B.Sc.", "B.Tech", "BCA",
                     "B.Com", "BA", "M.Sc.", "M.Tech", "MCA", "Other"],
                )
                college_name = st.text_input(AUTH_T["college"])
                passing_year = st.number_input(
                    AUTH_T["passing_year"], min_value=2000, max_value=2100,
                    value=date.today().year, step=1
                )
                register_submitted = st.form_submit_button(AUTH_T["create_button"])

            st.caption(AUTH_T["photo_note"])
            if register_submitted:
                clean_username = username.strip().lower()
                if not all([full_name.strip(), clean_username, email.strip(), mobile.strip(), password]):
                    st.error(AUTH_T["required"])
                elif not re.fullmatch(r"[a-z0-9_.]{3,20}", clean_username):
                    st.error(AUTH_T["username_error"])
                elif len(password) < 8:
                    st.error(AUTH_T["password_error"])
                elif password != confirm_password:
                    st.error(AUTH_T["password_match"])
                elif gender == "Select" or education == "Select":
                    st.error(AUTH_T["select_error"])
                elif not re.fullmatch(r"[0-9+()\-\s]{8,18}", mobile.strip()):
                    st.error(AUTH_T["mobile_error"])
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
                                AUTH_T["account_created"]
                            )
                            if signup_response.session:
                                supabase.postgrest.auth(signup_response.session.access_token)
                                st.session_state.supabase_access_token = signup_response.session.access_token
                                st.session_state.logged_in = True
                                st.session_state.student_email = signup_response.user.email
                                st.session_state.student_id = signup_response.user.id
                                load_student_profile()
                                load_student_settings()
                                st.session_state.main_menu = "Settings"
                                st.rerun()
                            else:
                                st.info(AUTH_T["confirm_note"])
                        else:
                            st.error(AUTH_T["creation_failed"])
                    except Exception as error:
                        st.error(f"{AUTH_T['registration_failed']} {error}")

            if st.button(AUTH_T["back_login"]):
                st.session_state.auth_page = "Login"
                st.rerun()

    with auth_col2:
        st.markdown(
            f"""
            <div style="background:linear-gradient(145deg,#263B63,#DCEEFF);
                        padding:34px;border-radius:22px;margin-top:30px;">
                <h2>{AUTH_T["build_confidence"]}</h2>
                <p>{AUTH_T["topics"]}</p>
                <p>{AUTH_T["feedback"]}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.stop()



# Ensure profile is loaded after a successful login.
if not st.session_state.profile:
    load_student_profile()

# Ensure saved settings are restored for the active student.
if (
    st.session_state.logged_in
    and st.session_state.student_id
    and st.session_state.get("settings_loaded_for_user") != st.session_state.student_id
):
    load_student_settings()


# --------------------------------------------------
# LANGUAGE TRANSLATIONS
# --------------------------------------------------
TRANSLATIONS = {
    "English": {
        "MAIN MENU": "MAIN MENU",
        "Dashboard": "Dashboard",
        "Practice": "Practice",
        "My Progress": "My Progress",
        "Revision": "Revision",
        "My Profile": "My Profile",
        "Settings": "Settings",
        "Categories": "Categories",
        "Learning & AI": "Learning & AI",
        "Professional & Engineering": "Professional & Engineering",
        "Logout": "Logout",
        "Welcome Back": "Welcome Back",
        "Improve your interview skills with AI practice.": "Improve your interview skills with AI practice.",
        "Your Learning Overview": "Your Learning Overview",
        "Questions Generated": "Questions Generated",
        "Answers Evaluated": "Answers Evaluated",
        "Instant Feedback": "Instant Feedback",
        "Practice Categories": "Practice Categories",
        "Choose Your Interview Topics": "Choose Your Interview Topics",
        "Interview Practice": 'Interview Practice',
        "Answer each question and receive instant AI feedback.": 'Answer each question and receive instant AI feedback.',
        "Please select topics from the Dashboard first.": 'Please select topics from the Dashboard first.',
        "Your selected topics:": 'Your selected topics:',
        "Generate 5 New Questions": 'Generate 5 New Questions',
        "Generating your 5 questions...": 'Generating your 5 questions...',
        "5 new questions generated!": '5 new questions generated!',
        "Question generation failed:": 'Question generation failed:',
        "Question": 'Question',
        "Type your answer here:": 'Type your answer here:',
        "Write your interview answer...": 'Write your interview answer...',
        "Evaluate My Answer": 'Evaluate My Answer',
        "Please write your answer first.": 'Please write your answer first.',
        "AI is evaluating your answer...": 'AI is evaluating your answer...',
        "Your answer and AI feedback have been saved!": 'Your answer and AI feedback have been saved!',
        "Evaluation failed:": 'Evaluation failed:',
        "AI Evaluation": 'AI Evaluation',
        "Next Question": 'Next Question',
        "You completed all 5 questions!": 'You completed all 5 questions!',
        "Start New Practice": 'Start New Practice',
        "Click 'Generate 5 New Questions' to begin your practice session.": "Click 'Generate 5 New Questions' to begin your practice session.",
        "My Learning Progress": 'My Learning Progress',
        "You have not evaluated any answers yet.": 'You have not evaluated any answers yet.',
        "Total Answers Evaluated": 'Total Answers Evaluated',
        "Practice by Topic": 'Practice by Topic',
        "Recent Practice": 'Recent Practice',
        "answers": 'answers',
        "Your answer:": 'Your answer:',
        "AI feedback:": 'AI feedback:',
        "Could not load your progress:": 'Could not load your progress:',
        "Revision Questions": 'Revision Questions',
        "Review questions you have already attempted.": 'Review questions you have already attempted.',
        "Your attempted questions will appear here after you evaluate answers.": 'Your attempted questions will appear here after you evaluate answers.',
        "Question:": 'Question:',
        "Your previous answer:": 'Your previous answer:',
        "Could not load revision questions:": 'Could not load revision questions:',
        "Your student profile and learning identity.": 'Your student profile and learning identity.',
        "Public profile": 'Public profile',
        "Private profile": 'Private profile',
        "Edit Profile": 'Edit Profile',
        "Personal Information": 'Personal Information',
        "Mobile Number": 'Mobile Number',
        "Date of Birth": 'Date of Birth',
        "Gender": 'Gender',
        "Education": 'Education',
        "College Name": 'College Name',
        "Passing Year": 'Passing Year',
        "Not added": 'Not added',
        "Manage your InterviewMate AI preferences and account.": 'Manage your InterviewMate AI preferences and account.',
        "Synchronization": 'Synchronization',
        "Automatic background sync": 'Automatic background sync',
        "Keep your practice activity saved to your account.": 'Keep your practice activity saved to your account.',
        "Sync interval": 'Sync interval',
        "Every time an answer is submitted": 'Every time an answer is submitted',
        "Every session": 'Every session',
        "Manual": 'Manual',
        "Sync on startup": 'Sync on startup',
        "Wi-Fi only for downloads": 'Wi-Fi only for downloads',
        "A preference for future downloadable learning material.": 'A preference for future downloadable learning material.',
        "Display": 'Display',
        "Display language": 'Display language',
        "Appearance": 'Appearance',
        "Dark": 'Dark',
        "Light": 'Light',
        "System default": 'System default',
        "Practice History": 'Practice History',
        "Auto cleanup completed practice": 'Auto cleanup completed practice',
        "Auto cleanup unanswered questions": 'Auto cleanup unanswered questions',
        "Your existing practice records are not deleted by changing these preferences.": 'Your existing practice records are not deleted by changing these preferences.',
        "Notifications": 'Notifications',
        "Enable in-app notification preferences.": 'Enable in-app notification preferences.',
        "Select notification sound": 'Select notification sound',
        "Vibrate": 'Vibrate',
        "Flash light": 'Flash light',
        "These are saved app preferences; browser push notifications and device vibration require a native/mobile app integration.": 'These are saved app preferences; browser push notifications and device vibration require a native/mobile app integration.',
        "Other": 'Other',
        "Feedback": 'Feedback',
        "Share your feedback": 'Share your feedback',
        "Submit Feedback": 'Submit Feedback',
        "Thank you! Your feedback is ready. Feedback storage will be connected in a later step.": 'Thank you! Your feedback is ready. Feedback storage will be connected in a later step.',
        "Please enter your feedback first.": 'Please enter your feedback first.',
        "Privacy Policy": 'Privacy Policy',
        "Reset Data Protection Consent": 'Reset Data Protection Consent',
        "About InterviewMate AI": 'About InterviewMate AI',
        "Profile & Privacy": 'Profile & Privacy',
        "Change Profile Photo": 'Change Profile Photo',
        "Full Name": 'Full Name',
        "Username": 'Username',
        "Email Address": 'Email Address',
        "Female": 'Female',
        "Male": 'Male',
        "Other gender": 'Other',
        "Save Profile Changes": 'Save Profile Changes',
        "Full name and username are required.": 'Full name and username are required.',
        "Username must be 3–20 characters using lowercase letters, numbers, _ or .": 'Username must be 3–20 characters using lowercase letters, numbers, _ or .',
        "Saving your profile...": 'Saving your profile...',
        "Your profile has been saved!": 'Your profile has been saved!',
        "Could not save your profile:": 'Could not save your profile:',
        "Save App Preferences": 'Save App Preferences',
        "Save Settings": 'Save Settings',
        "Your settings have been saved successfully!": 'Your settings have been saved successfully!',
        "Could not save settings:": 'Could not save settings:',
        "Account Security": 'Account Security',
        "New Password": 'New Password',
        "Confirm New Password": 'Confirm New Password',
        "Update Password": 'Update Password',
        "Password must contain at least 8 characters.": 'Password must contain at least 8 characters.',
        "Passwords do not match.": 'Passwords do not match.',
        "Password updated successfully.": 'Password updated successfully.',
        "Could not update password:": 'Could not update password:',
        "Log Out": 'Log Out',
    },
    "Hindi": {
        "MAIN MENU": "मुख्य मेन्यू",
        "Dashboard": "डैशबोर्ड",
        "Practice": "अभ्यास",
        "My Progress": "मेरी प्रगति",
        "Revision": "दोहराव",
        "My Profile": "मेरी प्रोफ़ाइल",
        "Settings": "सेटिंग्स",
        "Categories": "श्रेणियाँ",
        "Learning & AI": "लर्निंग और AI",
        "Professional & Engineering": "प्रोफेशनल और इंजीनियरिंग",
        "Logout": "लॉग आउट",
        "Welcome Back": "वापसी पर स्वागत है",
        "Improve your interview skills with AI practice.": "AI अभ्यास से अपने इंटरव्यू कौशल को बेहतर बनाएं।",
        "Your Learning Overview": "आपकी सीखने की जानकारी",
        "Questions Generated": "तैयार किए गए प्रश्न",
        "Answers Evaluated": "जाँचे गए उत्तर",
        "Instant Feedback": "तुरंत सुझाव",
        "Practice Categories": "अभ्यास की श्रेणियाँ",
        "Choose Your Interview Topics": "अपने इंटरव्यू विषय चुनें",
        "Interview Practice": 'इंटरव्यू अभ्यास',
        "Answer each question and receive instant AI feedback.": 'हर प्रश्न का उत्तर दें और तुरंत AI सुझाव प्राप्त करें।',
        "Please select topics from the Dashboard first.": 'कृपया पहले डैशबोर्ड से विषय चुनें।',
        "Your selected topics:": 'आपके चुने हुए विषय:',
        "Generate 5 New Questions": '5 नए प्रश्न तैयार करें',
        "Generating your 5 questions...": 'आपके 5 प्रश्न तैयार किए जा रहे हैं...',
        "5 new questions generated!": '5 नए प्रश्न तैयार हो गए!',
        "Question generation failed:": 'प्रश्न तैयार नहीं हो सके:',
        "Question": 'प्रश्न',
        "Type your answer here:": 'अपना उत्तर यहाँ लिखें:',
        "Write your interview answer...": 'अपना इंटरव्यू उत्तर लिखें...',
        "Evaluate My Answer": 'मेरे उत्तर का मूल्यांकन करें',
        "Please write your answer first.": 'कृपया पहले अपना उत्तर लिखें।',
        "AI is evaluating your answer...": 'AI आपके उत्तर का मूल्यांकन कर रहा है...',
        "Your answer and AI feedback have been saved!": 'आपका उत्तर और AI सुझाव सहेज दिए गए हैं!',
        "Evaluation failed:": 'मूल्यांकन विफल हुआ:',
        "AI Evaluation": 'AI मूल्यांकन',
        "Next Question": 'अगला प्रश्न',
        "You completed all 5 questions!": 'आपने सभी 5 प्रश्न पूरे कर लिए!',
        "Start New Practice": 'नया अभ्यास शुरू करें',
        "Click 'Generate 5 New Questions' to begin your practice session.": "अभ्यास शुरू करने के लिए '5 नए प्रश्न तैयार करें' पर क्लिक करें।",
        "My Learning Progress": 'मेरी सीखने की प्रगति',
        "You have not evaluated any answers yet.": 'आपने अभी तक किसी उत्तर का मूल्यांकन नहीं किया है।',
        "Total Answers Evaluated": 'कुल मूल्यांकित उत्तर',
        "Practice by Topic": 'विषय के अनुसार अभ्यास',
        "Recent Practice": 'हाल का अभ्यास',
        "answers": 'उत्तर',
        "Your answer:": 'आपका उत्तर:',
        "AI feedback:": 'AI सुझाव:',
        "Could not load your progress:": 'आपकी प्रगति लोड नहीं हो सकी:',
        "Revision Questions": 'पुनरावृत्ति प्रश्न',
        "Review questions you have already attempted.": 'उन प्रश्नों को दोबारा देखें जिनका आपने पहले अभ्यास किया है।',
        "Your attempted questions will appear here after you evaluate answers.": 'आपके अभ्यास किए गए प्रश्न उत्तरों का मूल्यांकन करने के बाद यहाँ दिखाई देंगे।',
        "Question:": 'प्रश्न:',
        "Your previous answer:": 'आपका पिछला उत्तर:',
        "Could not load revision questions:": 'पुनरावृत्ति प्रश्न लोड नहीं हो सके:',
        "Your student profile and learning identity.": 'आपकी छात्र प्रोफ़ाइल और सीखने की पहचान।',
        "Public profile": 'सार्वजनिक प्रोफ़ाइल',
        "Private profile": 'निजी प्रोफ़ाइल',
        "Edit Profile": 'प्रोफ़ाइल संपादित करें',
        "Personal Information": 'व्यक्तिगत जानकारी',
        "Mobile Number": 'मोबाइल नंबर',
        "Date of Birth": 'जन्म तिथि',
        "Gender": 'लिंग',
        "Education": 'शिक्षा',
        "College Name": 'कॉलेज का नाम',
        "Passing Year": 'उत्तीर्ण वर्ष',
        "Not added": 'जोड़ा नहीं गया',
        "Manage your InterviewMate AI preferences and account.": 'अपनी InterviewMate AI प्राथमिकताओं और खाते को प्रबंधित करें।',
        "Synchronization": 'सिंक्रोनाइज़ेशन',
        "Automatic background sync": 'स्वचालित बैकग्राउंड सिंक',
        "Keep your practice activity saved to your account.": 'अपनी अभ्यास गतिविधि खाते में सेव रखें।',
        "Sync interval": 'सिंक अंतराल',
        "Every time an answer is submitted": 'हर बार उत्तर जमा करने पर',
        "Every session": 'हर सत्र',
        "Manual": 'मैन्युअल',
        "Sync on startup": 'शुरू होने पर सिंक करें',
        "Wi-Fi only for downloads": 'डाउनलोड के लिए केवल Wi-Fi',
        "A preference for future downloadable learning material.": 'भविष्य में डाउनलोड होने वाली अध्ययन सामग्री के लिए प्राथमिकता।',
        "Display": 'प्रदर्शन',
        "Display language": 'प्रदर्शन भाषा',
        "Appearance": 'दिखावट',
        "Dark": 'डार्क',
        "Light": 'लाइट',
        "System default": 'सिस्टम डिफ़ॉल्ट',
        "Practice History": 'अभ्यास इतिहास',
        "Auto cleanup completed practice": 'पूरे किए गए अभ्यास को अपने आप हटाएँ',
        "Auto cleanup unanswered questions": 'बिना उत्तर वाले प्रश्नों को अपने आप हटाएँ',
        "Your existing practice records are not deleted by changing these preferences.": 'इन प्राथमिकताओं को बदलने से आपके पुराने अभ्यास रिकॉर्ड हटाए नहीं जाते।',
        "Notifications": 'सूचनाएँ',
        "Enable in-app notification preferences.": 'ऐप में सूचना प्राथमिकताएँ सक्षम करें।',
        "Select notification sound": 'सूचना ध्वनि चुनें',
        "Vibrate": 'वाइब्रेट',
        "Flash light": 'फ्लैश लाइट',
        "These are saved app preferences; browser push notifications and device vibration require a native/mobile app integration.": 'ये सेव की गई ऐप प्राथमिकताएँ हैं; ब्राउज़र पुश नोटिफिकेशन और डिवाइस वाइब्रेशन के लिए मोबाइल ऐप इंटीग्रेशन आवश्यक है।',
        "Other": 'अन्य',
        "Feedback": 'प्रतिक्रिया',
        "Share your feedback": 'अपनी प्रतिक्रिया साझा करें',
        "Submit Feedback": 'प्रतिक्रिया भेजें',
        "Thank you! Your feedback is ready. Feedback storage will be connected in a later step.": 'धन्यवाद! आपकी प्रतिक्रिया तैयार है। इसे सेव करने की सुविधा बाद में जोड़ी जाएगी।',
        "Please enter your feedback first.": 'कृपया पहले अपनी प्रतिक्रिया लिखें।',
        "Privacy Policy": 'गोपनीयता नीति',
        "Reset Data Protection Consent": 'डेटा सुरक्षा सहमति रीसेट करें',
        "About InterviewMate AI": 'InterviewMate AI के बारे में',
        "Profile & Privacy": 'प्रोफ़ाइल और गोपनीयता',
        "Change Profile Photo": 'प्रोफ़ाइल फोटो बदलें',
        "Full Name": 'पूरा नाम',
        "Username": 'यूज़रनेम',
        "Email Address": 'ईमेल पता',
        "Female": 'महिला',
        "Male": 'पुरुष',
        "Other gender": 'अन्य',
        "Save Profile Changes": 'प्रोफ़ाइल बदलाव सेव करें',
        "Full name and username are required.": 'पूरा नाम और यूज़रनेम आवश्यक हैं।',
        "Username must be 3–20 characters using lowercase letters, numbers, _ or .": 'यूज़रनेम 3–20 अक्षरों का होना चाहिए और इसमें छोटे अक्षर, अंक, _ या . का उपयोग करें।',
        "Saving your profile...": 'आपकी प्रोफ़ाइल सेव हो रही है...',
        "Your profile has been saved!": 'आपकी प्रोफ़ाइल सेव हो गई है!',
        "Could not save your profile:": 'प्रोफ़ाइल सेव नहीं हो सकी:',
        "Save App Preferences": 'ऐप प्राथमिकताएँ सेव करें',
        "Save Settings": 'सेटिंग्स सेव करें',
        "Your settings have been saved successfully!": 'आपकी सेटिंग्स सफलतापूर्वक सेव हो गई हैं!',
        "Could not save settings:": 'सेटिंग्स सेव नहीं हो सकीं:',
        "Account Security": 'खाता सुरक्षा',
        "New Password": 'नया पासवर्ड',
        "Confirm New Password": 'नया पासवर्ड दोबारा दर्ज करें',
        "Update Password": 'पासवर्ड अपडेट करें',
        "Password must contain at least 8 characters.": 'पासवर्ड में कम से कम 8 अक्षर होने चाहिए।',
        "Passwords do not match.": 'दोनों पासवर्ड मेल नहीं खाते।',
        "Password updated successfully.": 'पासवर्ड सफलतापूर्वक अपडेट हो गया।',
        "Could not update password:": 'पासवर्ड अपडेट नहीं हो सका:',
        "Log Out": 'लॉग आउट',
    },
    "Marathi": {
        "MAIN MENU": "मुख्य मेनू",
        "Dashboard": "डॅशबोर्ड",
        "Practice": "सराव",
        "My Progress": "माझी प्रगती",
        "Revision": "उजळणी",
        "My Profile": "माझे प्रोफाइल",
        "Settings": "सेटिंग्ज",
        "Categories": "विभाग",
        "Learning & AI": "शिक्षण आणि AI",
        "Professional & Engineering": "व्यावसायिक आणि अभियांत्रिकी",
        "Logout": "लॉग आउट",
        "Welcome Back": "परत स्वागत आहे",
        "Improve your interview skills with AI practice.": "AI सरावाद्वारे तुमची मुलाखत कौशल्ये सुधारा.",
        "Your Learning Overview": "तुमच्या शिक्षणाचा आढावा",
        "Questions Generated": "तयार केलेले प्रश्न",
        "Answers Evaluated": "तपासलेली उत्तरे",
        "Instant Feedback": "तात्काळ अभिप्राय",
        "Practice Categories": "सरावाचे विभाग",
        "Choose Your Interview Topics": "तुमचे मुलाखतीचे विषय निवडा",
        "Interview Practice": 'मुलाखत सराव',
        "Answer each question and receive instant AI feedback.": 'प्रत्येक प्रश्नाचे उत्तर द्या आणि त्वरित AI अभिप्राय मिळवा.',
        "Please select topics from the Dashboard first.": 'कृपया आधी डॅशबोर्डवरून विषय निवडा.',
        "Your selected topics:": 'तुम्ही निवडलेले विषय:',
        "Generate 5 New Questions": '५ नवीन प्रश्न तयार करा',
        "Generating your 5 questions...": 'तुमचे ५ प्रश्न तयार होत आहेत...',
        "5 new questions generated!": '५ नवीन प्रश्न तयार झाले!',
        "Question generation failed:": 'प्रश्न तयार करण्यात अयशस्वी:',
        "Question": 'प्रश्न',
        "Type your answer here:": 'तुमचे उत्तर येथे लिहा:',
        "Write your interview answer...": 'तुमचे मुलाखतीचे उत्तर लिहा...',
        "Evaluate My Answer": 'माझ्या उत्तराचे मूल्यांकन करा',
        "Please write your answer first.": 'कृपया आधी तुमचे उत्तर लिहा.',
        "AI is evaluating your answer...": 'AI तुमच्या उत्तराचे मूल्यांकन करत आहे...',
        "Your answer and AI feedback have been saved!": 'तुमचे उत्तर आणि AI अभिप्राय जतन केले आहेत!',
        "Evaluation failed:": 'मूल्यांकन अयशस्वी:',
        "AI Evaluation": 'AI मूल्यांकन',
        "Next Question": 'पुढील प्रश्न',
        "You completed all 5 questions!": 'तुम्ही सर्व ५ प्रश्न पूर्ण केले!',
        "Start New Practice": 'नवीन सराव सुरू करा',
        "Click 'Generate 5 New Questions' to begin your practice session.": "सराव सुरू करण्यासाठी '५ नवीन प्रश्न तयार करा' वर क्लिक करा.",
        "My Learning Progress": 'माझी शिकण्याची प्रगती',
        "You have not evaluated any answers yet.": 'तुम्ही अद्याप कोणत्याही उत्तराचे मूल्यांकन केलेले नाही.',
        "Total Answers Evaluated": 'एकूण मूल्यांकन केलेली उत्तरे',
        "Practice by Topic": 'विषयानुसार सराव',
        "Recent Practice": 'अलीकडील सराव',
        "answers": 'उत्तरे',
        "Your answer:": 'तुमचे उत्तर:',
        "AI feedback:": 'AI अभिप्राय:',
        "Could not load your progress:": 'तुमची प्रगती लोड करता आली नाही:',
        "Revision Questions": 'उजळणी प्रश्न',
        "Review questions you have already attempted.": 'तुम्ही आधी सराव केलेले प्रश्न पुन्हा पाहा.',
        "Your attempted questions will appear here after you evaluate answers.": 'तुम्ही उत्तरांचे मूल्यांकन केल्यानंतर सराव केलेले प्रश्न येथे दिसतील.',
        "Question:": 'प्रश्न:',
        "Your previous answer:": 'तुमचे मागील उत्तर:',
        "Could not load revision questions:": 'उजळणी प्रश्न लोड करता आले नाहीत:',
        "Your student profile and learning identity.": 'तुमची विद्यार्थी प्रोफाइल आणि शिकण्याची ओळख.',
        "Public profile": 'सार्वजनिक प्रोफाइल',
        "Private profile": 'खाजगी प्रोफाइल',
        "Edit Profile": 'प्रोफाइल संपादित करा',
        "Personal Information": 'वैयक्तिक माहिती',
        "Mobile Number": 'मोबाईल नंबर',
        "Date of Birth": 'जन्मतारीख',
        "Gender": 'लिंग',
        "Education": 'शिक्षण',
        "College Name": 'महाविद्यालयाचे नाव',
        "Passing Year": 'उत्तीर्ण वर्ष',
        "Not added": 'जोडलेले नाही',
        "Manage your InterviewMate AI preferences and account.": 'तुमच्या InterviewMate AI प्राधान्ये आणि खाते व्यवस्थापित करा.',
        "Synchronization": 'सिंक्रोनाइझेशन',
        "Automatic background sync": 'स्वयंचलित बॅकग्राउंड सिंक',
        "Keep your practice activity saved to your account.": 'तुमचा सराव तुमच्या खात्यात सेव्ह ठेवा.',
        "Sync interval": 'सिंक अंतराल',
        "Every time an answer is submitted": 'प्रत्येक उत्तर सबमिट केल्यावर',
        "Every session": 'प्रत्येक सत्र',
        "Manual": 'मॅन्युअल',
        "Sync on startup": 'सुरू होताना सिंक करा',
        "Wi-Fi only for downloads": 'डाउनलोडसाठी फक्त Wi-Fi',
        "A preference for future downloadable learning material.": 'भविष्यात डाउनलोड होणाऱ्या अभ्यास साहित्याची पसंती.',
        "Display": 'प्रदर्शन',
        "Display language": 'प्रदर्शन भाषा',
        "Appearance": 'दिसणे',
        "Dark": 'डार्क',
        "Light": 'लाइट',
        "System default": 'सिस्टम डीफॉल्ट',
        "Practice History": 'सराव इतिहास',
        "Auto cleanup completed practice": 'पूर्ण झालेला सराव आपोआप हटवा',
        "Auto cleanup unanswered questions": 'अनुत्तरित प्रश्न आपोआप हटवा',
        "Your existing practice records are not deleted by changing these preferences.": 'या पसंती बदलल्याने तुमचे जुने सराव रेकॉर्ड हटवले जाणार नाहीत.',
        "Notifications": 'सूचना',
        "Enable in-app notification preferences.": 'अॅपमधील सूचना प्राधान्ये सक्षम करा.',
        "Select notification sound": 'सूचना आवाज निवडा',
        "Vibrate": 'व्हायब्रेट',
        "Flash light": 'फ्लॅश लाईट',
        "These are saved app preferences; browser push notifications and device vibration require a native/mobile app integration.": 'ही सेव्ह केलेली अॅप प्राधान्ये आहेत; ब्राउझर सूचना आणि डिव्हाइस व्हायब्रेशनसाठी मोबाइल अॅप इंटिग्रेशन आवश्यक आहे.',
        "Other": 'इतर',
        "Feedback": 'अभिप्राय',
        "Share your feedback": 'तुमचा अभिप्राय द्या',
        "Submit Feedback": 'अभिप्राय सबमिट करा',
        "Thank you! Your feedback is ready. Feedback storage will be connected in a later step.": 'धन्यवाद! तुमचा अभिप्राय तयार आहे. तो सेव्ह करण्याची सुविधा नंतर जोडली जाईल.',
        "Please enter your feedback first.": 'कृपया आधी तुमचा अभिप्राय लिहा.',
        "Privacy Policy": 'गोपनीयता धोरण',
        "Reset Data Protection Consent": 'डेटा संरक्षण संमती रीसेट करा',
        "About InterviewMate AI": 'InterviewMate AI बद्दल',
        "Profile & Privacy": 'प्रोफाइल आणि गोपनीयता',
        "Change Profile Photo": 'प्रोफाइल फोटो बदला',
        "Full Name": 'पूर्ण नाव',
        "Username": 'यूजरनेम',
        "Email Address": 'ईमेल पत्ता',
        "Female": 'स्त्री',
        "Male": 'पुरुष',
        "Other gender": 'इतर',
        "Save Profile Changes": 'प्रोफाइलमधील बदल सेव्ह करा',
        "Full name and username are required.": 'पूर्ण नाव आणि यूजरनेम आवश्यक आहेत.',
        "Username must be 3–20 characters using lowercase letters, numbers, _ or .": 'यूजरनेम 3–20 अक्षरांचे असावे आणि त्यात लहान अक्षरे, अंक, _ किंवा . वापरा.',
        "Saving your profile...": 'तुमची प्रोफाइल सेव्ह होत आहे...',
        "Your profile has been saved!": 'तुमची प्रोफाइल सेव्ह झाली!',
        "Could not save your profile:": 'प्रोफाइल सेव्ह करता आली नाही:',
        "Save App Preferences": 'अॅप प्राधान्ये सेव्ह करा',
        "Save Settings": 'सेटिंग्ज सेव्ह करा',
        "Your settings have been saved successfully!": 'तुमच्या सेटिंग्ज यशस्वीरित्या सेव्ह झाल्या!',
        "Could not save settings:": 'सेटिंग्ज सेव्ह करता आल्या नाहीत:',
        "Account Security": 'खाते सुरक्षा',
        "New Password": 'नवीन पासवर्ड',
        "Confirm New Password": 'नवीन पासवर्ड पुन्हा लिहा',
        "Update Password": 'पासवर्ड अपडेट करा',
        "Password must contain at least 8 characters.": 'पासवर्डमध्ये किमान 8 अक्षरे असणे आवश्यक आहे.',
        "Passwords do not match.": 'दोन्ही पासवर्ड जुळत नाहीत.',
        "Password updated successfully.": 'पासवर्ड यशस्वीरित्या अपडेट झाला.',
        "Could not update password:": 'पासवर्ड अपडेट करता आला नाही:',
        "Log Out": 'लॉग आउट',
    },
}

current_language = st.session_state.get("setting_language", "English")
T = TRANSLATIONS.get(current_language, TRANSLATIONS["English"])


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
    st.title("InterviewMate AI")
    st.caption(app_translate("AI Interview Learning Platform"))
    st.divider()

    profile = st.session_state.profile or {}
    avatar_url = profile.get("avatar_url")

    st.markdown(
        "<div style='text-align:center; padding:10px 0;'>",
        unsafe_allow_html=True,
    )

    if avatar_url:
        st.markdown(
            f"""
            <div style="display:flex; justify-content:center; margin-bottom:10px;">
                <img src="{avatar_url}"
                style="width:78px;height:78px;border-radius:50%;
                object-fit:cover;border:3px solid #8171F8;">
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            "<div style='width:78px;height:78px;border-radius:50%;"
            "background:#B8D8F5;display:flex;align-items:center;"
            "justify-content:center;font-size:34px;margin:0 auto 10px;'>👤</div>",
            unsafe_allow_html=True,
        )

    st.markdown(
        f"""
        <div style="text-align:center; width:100%;">
            <div style="font-weight:700; font-size:16px;">
                {profile.get('full_name') or 'Student'}
            </div>
            <div style="color:#000000;font-size:12px;margin-top:4px;">
                @{profile.get('username') or 'username not set'}
            </div>
            <div style="color:#000000;font-size:11px;margin-top:4px;">
                {st.session_state.student_email}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("</div>", unsafe_allow_html=True)

    if st.session_state.get("pending_page"):
        target_page = st.session_state.pop("pending_page")
        current_page = st.session_state.main_menu

        if target_page != current_page:
            history = st.session_state.setdefault("page_history", [])
            history.append(current_page)

        st.session_state.main_menu = target_page

    menu_items = [
        ("Dashboard", ":material/dashboard:"),
        ("Practice", ":material/menu_book:"),
        ("My Progress", ":material/monitoring:"),
        ("Revision", ":material/replay:"),
        ("My Profile", ":material/account_circle:"),
        ("Settings", ":material/settings:"),
    ]

    menu_labels = [item[0] for item in menu_items]

    st.caption(T["MAIN MENU"])

    for menu_label, menu_icon in menu_items:
        display_label = T.get(menu_label, menu_label)

        if st.button(
            display_label,
            key=f"navigation_{menu_label}",
            icon=menu_icon,
            use_container_width=True,
            type="primary" if st.session_state.main_menu == menu_label else "secondary",
        ):
            current_page = st.session_state.main_menu
            if current_page != menu_label:
                history = st.session_state.setdefault("page_history", [])
                history.append(current_page)
            st.session_state.main_menu = menu_label
            st.rerun()

    page = st.session_state.main_menu


    st.markdown(f"### {T['Categories']}")
    first_category_group = [
        "Python", "Machine Learning", "Generative AI", "Data Structures", "HR Questions"
    ]
    second_category_group = [
        "Sales Associate Q&A", "Waiters Q&A", "CS/IT Engineer Q&A",
        "Microprocessor Q&A", "SQL Database Q&A", "C/C++ Q&A",
        "Java Programmer", "Networking Engineer", "Civil Engineer",
        "Mechanical Engineering"
    ]
    category_icons = {
        "Python": ":material/code:",
        "Machine Learning": ":material/model_training:",
        "Generative AI": ":material/auto_awesome:",
        "Data Structures": ":material/account_tree:",
        "HR Questions": ":material/groups:",
        "Sales Associate Q&A": ":material/point_of_sale:",
        "Waiters Q&A": ":material/restaurant:",
        "CS/IT Engineer Q&A": ":material/computer:",
        "Microprocessor Q&A": ":material/memory:",
        "SQL Database Q&A": ":material/database:",
        "C/C++ Q&A": ":material/terminal:",
        "Java Programmer": ":material/coffee:",
        "Networking Engineer": ":material/lan:",
        "Civil Engineer": ":material/construction:",
        "Mechanical Engineering": ":material/settings:",
    }

    with st.expander(T["Learning & AI"], expanded=True):
        for category in first_category_group:
            if st.button(
                category,
                key=f"side_category_{category}",
                icon=category_icons[category],
                use_container_width=True
            ):
                st.session_state.selected_topics = [category]
                st.session_state.practice_topics = [category]
                st.session_state.generated_questions = []
                st.session_state.current_question = 0
                st.session_state.answer_feedback = {}
                st.session_state.pending_page = "Practice"
                st.rerun()
    with st.expander(T["Professional & Engineering"]):
        for category in second_category_group:
            if st.button(
                category,
                key=f"side_category_{category}",
                icon=category_icons[category],
                use_container_width=True
            ):
                st.session_state.selected_topics = [category]
                st.session_state.practice_topics = [category]
                st.session_state.generated_questions = []
                st.session_state.current_question = 0
                st.session_state.answer_feedback = {}
                st.session_state.pending_page = "Practice"
                st.rerun()

    st.divider()
    if st.button(T["Logout"]):
        try:
            supabase.auth.sign_out()
        except Exception:
            pass
        reset_login_state()
        st.rerun()


# --------------------------------------------------
# Main app arrow navigation
page_history = st.session_state.setdefault("page_history", [])

if st.button(
    " ",
    key="app_internal_back_arrow",
    icon=":material/arrow_back:",
    help="Go to previous page",
    type="tertiary",
    width="content",
    disabled=not page_history,
):
    previous_page = page_history.pop()
    st.session_state.main_menu = previous_page
    st.rerun()

# MY PROFILE
# --------------------------------------------------
if page == "My Profile":
    profile = st.session_state.profile or {}
    st.title(f":material/account_circle: {T['My Profile']}")
    st.caption(T["Your student profile and learning identity."])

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
                'background:#B8D8F5;display:flex;align-items:center;justify-content:center;'
                'font-size:72px;">👤</div>',
                unsafe_allow_html=True,
            )
    with info_col:
        st.subheader(profile.get("full_name") or app_translate("Student"))
        st.write(f"@{profile.get('username') or 'username not set'}")
        st.caption(st.session_state.student_email)
        st.write(f"🌐 {T['Public profile']}" if profile.get("is_public") else f"🔒 {T['Private profile']}")
        if st.button(f"✏️ {T['Edit Profile']}", key="profile_edit_button"):
            st.session_state.pending_page = "Settings"
            st.rerun()

    st.divider()
    st.subheader(T["Personal Information"])
    details = [
        (T["Mobile Number"], profile.get("mobile")),
        (T["Date of Birth"], profile.get("date_of_birth")),
        (T["Gender"], profile.get("gender")),
        (T["Education"], profile.get("education")),
        (T["College Name"], profile.get("college_name")),
        (T["Passing Year"], profile.get("passing_year")),
    ]
    detail_cols = st.columns(2)
    for index, (label, value) in enumerate(details):
        with detail_cols[index % 2]:
            shown_value = value if value not in (None, "") else T["Not added"]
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
        "<div style='background:#EAF4FF;color:#263B53;padding:16px 22px;border-radius:10px;'>"
        "<h1 style='color:#263B53;margin:0;'>← &nbsp; Settings</h1></div>",
        unsafe_allow_html=True,
    )
    st.caption(T["Manage your InterviewMate AI preferences and account."])

    st.markdown(f"### <span style='color:#20A6D2;'>{T['Synchronization']}</span>", unsafe_allow_html=True)
    st.toggle(T["Automatic background sync"], key="setting_auto_save", help="Keep your practice activity saved to your account.")
    st.selectbox(T["Sync interval"], ["Every time an answer is submitted", "Every session", "Manual"], key="setting_sync_interval")
    st.toggle(T["Sync on startup"], key="setting_sync_startup")
    st.toggle(T["Wi-Fi only for downloads"], key="setting_wifi_only", help="A preference for future downloadable learning material.")

    st.divider()
    st.markdown(f"### <span style='color:#20A6D2;'>{T['Display']}</span>", unsafe_allow_html=True)
    st.selectbox(T["Display language"], ["English", "Hindi", "Marathi"], key="setting_language")
    st.selectbox(T["Appearance"], ["Dark", "Light", "System default"], key="setting_appearance")

    st.divider()
    st.markdown(f"### <span style='color:#20A6D2;'>{T['Practice History']}</span>", unsafe_allow_html=True)
    st.selectbox(T["Auto cleanup completed practice"], ["Never", "30 days", "60 days", "90 days"], key="setting_cleanup_read")
    st.selectbox(T["Auto cleanup unanswered questions"], ["Never", "7 days", "30 days", "60 days"], key="setting_cleanup_unread")
    st.caption(T["Your existing practice records are not deleted by changing these preferences."])

    st.divider()
    st.markdown(f"### <span style='color:#20A6D2;'>{T['Notifications']}</span>", unsafe_allow_html=True)
    st.toggle(T["Notifications"], key="setting_notifications", help="Enable in-app notification preferences.")
    st.selectbox(T["Select notification sound"], ["Default", "Soft", "None"], key="setting_ringtone")
    st.toggle(T["Vibrate"], key="setting_vibrate")
    st.toggle(T["Flash light"], key="setting_flash")
    st.caption(T["These are saved app preferences; browser push notifications and device vibration require a native/mobile app integration."])

    st.divider()
    st.markdown(f"### <span style='color:#20A6D2;'>{T['Other']}</span>", unsafe_allow_html=True)
    with st.expander(T["Feedback"]):
        feedback_text = st.text_area(T["Share your feedback"], key="settings_feedback_text")
        if st.button(T["Submit Feedback"], key="submit_settings_feedback"):
            if feedback_text.strip():
                st.success(T["Thank you! Your feedback is ready. Feedback storage will be connected in a later step."])
            else:
                st.warning(T["Please enter your feedback first."])
    with st.expander(T["Privacy Policy"]):
        st.write("Your account details, profile, interview questions and answers are stored in your InterviewMate AI account using Supabase. Your profile visibility follows the public/private setting you choose.")
    with st.expander(T["Reset Data Protection Consent"]):
        st.warning(app_translate("This app does not currently store a separate data-protection consent record. No data will be reset here."))
    with st.expander(T["About InterviewMate AI"]):
        st.write("InterviewMate AI helps students practice interview questions, receive AI-powered feedback and review learning progress.")
        st.caption(app_translate("Version 1.0"))

    st.divider()
    st.subheader(T["Profile & Privacy"])
    with st.form("settings_profile_form"):
        uploaded_photo = st.file_uploader(T["Change Profile Photo"], type=["jpg", "jpeg", "png", "webp"])
        edit_name = st.text_input(T["Full Name"], value=profile.get("full_name") or "")
        edit_username = st.text_input(T["Username"], value=profile.get("username") or "")
        st.text_input(T["Email Address"], value=st.session_state.student_email, disabled=True)
        edit_mobile = st.text_input(T["Mobile Number"], value=profile.get("mobile") or "")
        gender_options = ["Female", "Male", "Other"]
        edit_gender = st.selectbox(T["Gender"], gender_options, format_func=lambda value: T.get(value, T.get("Other gender", value) if value == "Other" else value), index=gender_options.index(profile.get("gender")) if profile.get("gender") in gender_options else 0)
        edit_education = st.text_input(T["Education"], value=profile.get("education") or "")
        edit_college = st.text_input(T["College Name"], value=profile.get("college_name") or "")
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
        save_profile_clicked = st.form_submit_button(T["Save Profile Changes"])

    if save_profile_clicked:
        clean_username = edit_username.strip().lower()
        if not edit_name.strip() or not clean_username:
            st.error(T["Full name and username are required."])
        elif not re.fullmatch(r"[a-z0-9_.]{3,20}", clean_username):
            st.error(T["Username must be 3–20 characters using lowercase letters, numbers, _ or ."])
        else:
            try:
                with st.spinner(T["Saving your profile..."]):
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
                st.success(T["Your profile has been saved!"])
                st.rerun()
            except Exception as error:
                st.error(f"{T['Could not save your profile:']} {error}")

    st.divider()
    st.subheader(T["Save App Preferences"])

    if st.button(T["Save Settings"], key="save_student_settings_button"):
        try:
            settings_data = {
                "user_id": st.session_state.student_id,
                "auto_save": st.session_state.setting_auto_save,
                "sync_interval": st.session_state.setting_sync_interval,
                "sync_startup": st.session_state.setting_sync_startup,
                "wifi_only": st.session_state.setting_wifi_only,
                "language": st.session_state.setting_language,
                "appearance": st.session_state.setting_appearance,
                "cleanup_read": st.session_state.setting_cleanup_read,
                "cleanup_unread": st.session_state.setting_cleanup_unread,
                "notifications": st.session_state.setting_notifications,
                "ringtone": st.session_state.setting_ringtone,
                "vibrate": st.session_state.setting_vibrate,
                "flash": st.session_state.setting_flash,
                "updated_at": date.today().isoformat(),
            }

            save_student_settings(settings_data)
            st.success(T["Your settings have been saved successfully!"])

        except Exception as error:
            st.error(f"{T['Could not save settings:']} {error}")

    st.divider()
    st.subheader(T["Account Security"])
    with st.form("change_password_form"):
        new_password = st.text_input(T["New Password"], type="password")
        confirm_new_password = st.text_input(T["Confirm New Password"], type="password")
        change_password_clicked = st.form_submit_button(T["Update Password"])
    if change_password_clicked:
        if len(new_password) < 8:
            st.error(T["Password must contain at least 8 characters."])
        elif new_password != confirm_new_password:
            st.error(T["Passwords do not match."])
        else:
            try:
                supabase.auth.update_user({"password": new_password})
                st.success(T["Password updated successfully."])
            except Exception as error:
                st.error(f"{T['Could not update password:']} {error}")

    if st.button(T["Log Out"], key="settings_logout_button"):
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
    st.title(f":material/waving_hand: {T['Welcome Back']}, {display_name}!")
    st.write(T["Improve your interview skills with AI practice."])
    st.divider()
    st.subheader(f":material/monitoring: {T['Your Learning Overview']}")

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
        (str(question_count), T["Questions Generated"]),
        (str(practiced_count), T["Answers Evaluated"]),
        ("AI", T["Instant Feedback"]),
        ("15", T["Practice Categories"]),
    ]
    for col, (value, label) in zip(columns, metrics):
        with col:
            st.markdown(
                f'<div class="metric-card"><h2>{value}</h2><p>{label}</p></div>',
                unsafe_allow_html=True,
            )

    st.divider()
    st.subheader(f":material/library_books: {T['Choose Your Interview Topics']}")
    st.markdown(f"### {T['Learning & AI']} Categories")
    first_topics = [
        ("🐍", "Python"),
        ("🤖", "Machine Learning"),
        ("✨", "Generative AI"),
        ("🌳", "Data Structures"),
        ("👔", "HR Questions"),
    ]
    st.markdown(f"### {T['Professional & Engineering']} Categories")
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
                    topic_details = {
                        "Python": ("PY", "Programming fundamentals and coding"),
                        "Machine Learning": ("ML", "Algorithms and model concepts"),
                        "Generative AI": ("AI", "LLMs, prompts and AI applications"),
                        "Data Structures": ("DS", "Core structures and problem solving"),
                        "HR Questions": ("HR", "Communication and interview skills"),
                        "Sales Associate Q&A": ("SA", "Sales and customer interaction"),
                        "Waiters Q&A": ("WA", "Hospitality and service skills"),
                        "CS/IT Engineer Q&A": ("IT", "Computer science and IT concepts"),
                        "Microprocessor Q&A": ("MP", "Processor architecture and concepts"),
                        "SQL Database Q&A": ("SQL", "Queries and database management"),
                        "C/C++ Q&A": ("C++", "Programming and language concepts"),
                        "Java Programmer": ("JV", "Java programming concepts"),
                        "Networking Engineer": ("NW", "Networks and connectivity"),
                        "Civil Engineer": ("CE", "Civil engineering fundamentals"),
                        "Mechanical Engineering": ("ME", "Mechanical engineering concepts"),
                    }
                    short_icon, description = topic_details.get(
                        name, ("IN", "Interview preparation and practice")
                    )
                    st.markdown(
                        f'<div class="topic-card">'
                        f'<div class="topic-icon">{short_icon}</div>'
                        f'<h3>{name}</h3>'
                        f'<p>{description}</p></div>',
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
    st.button(T.get("Start Interview Practice", "Start Interview Practice"), icon=":material/rocket_launch:", on_click=start_practice)
    if st.session_state.start_error:
        st.warning(app_translate("Please select at least one topic."))


# --------------------------------------------------
# PRACTICE
# --------------------------------------------------
elif page == "Practice":
    st.title(f":material/menu_book: {T['Interview Practice']}")
    st.write(T["Answer each question and receive instant AI feedback."])
    topics = st.session_state.practice_topics
    student_id = st.session_state.student_id

    if not topics:
        st.warning(T["Please select topics from the Dashboard first."])
    else:
        st.write(T["Your selected topics:"], ", ".join(topics))

        if st.button(f"🚀 {T['Generate 5 New Questions']}"):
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
                with st.spinner(T["Generating your 5 questions..."]):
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
                st.success(T["5 new questions generated!"])
                st.rerun()
            except Exception as error:
                st.error(f"{T['Question generation failed:']} {error}")

        questions = st.session_state.generated_questions
        if questions:
            total = len(questions)
            current = st.session_state.current_question
            if current < total:
                item = questions[current]
                st.progress((current + 1) / total)
                st.caption(f"{T['Question']} {current + 1} / {total}")
                st.subheader(item["topic"])
                st.markdown(f"### {item['question']}")

                answer = st.text_area(
                    f"✍️ {T['Type your answer here:']}",
                    key=f"answer_{current}",
                    height=150,
                    placeholder=T["Write your interview answer..."],
                )

                if st.button(f"🤖 {T['Evaluate My Answer']}", key=f"evaluate_{current}"):
                    if not answer.strip():
                        st.warning(T["Please write your answer first."])
                    else:
                        try:
                            with st.spinner(T["AI is evaluating your answer..."]):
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
                            st.success(T["Your answer and AI feedback have been saved!"])
                            st.rerun()
                        except Exception as error:
                            st.error(f"{app_translate('Evaluation failed:')} {error}")

                if current in st.session_state.answer_feedback:
                    st.divider()
                    st.subheader(f":material/psychology: {T['AI Evaluation']}")
                    st.markdown(st.session_state.answer_feedback[current])
                    if current < total - 1:
                        if st.button(f"➡️ {T['Next Question']}", key=f"next_{current}"):
                            st.session_state.current_question += 1
                            st.rerun()
                    else:
                        st.success(f"🎉 {T['You completed all 5 questions!']}")
                        if st.button(f"🔄 {T['Start New Practice']}"):
                            st.session_state.generated_questions = []
                            st.session_state.current_question = 0
                            st.session_state.answer_feedback = {}
                            st.rerun()
        else:
            st.info(T["Click 'Generate 5 New Questions' to begin your practice session."])


# --------------------------------------------------
# MY PROGRESS
# --------------------------------------------------
elif page == "My Progress":
    st.title(f":material/analytics: {T['My Learning Progress']}")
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
            st.info(T["You have not evaluated any answers yet."])
        else:
            st.metric(T["Total Answers Evaluated"], len(answers))
            topic_counts = {}
            for row in answers:
                topic = row.get("topic", "Other")
                topic_counts[topic] = topic_counts.get(topic, 0) + 1
            st.subheader(T["Practice by Topic"])
            for topic, count in topic_counts.items():
                st.write(f"**{topic}:** {count} {T['answers']}")
            st.divider()
            st.subheader(T["Recent Practice"])
            for row in answers:
                with st.expander(f"{row.get('topic', 'Topic')} — {row.get('question', '')}"):
                    st.write(f"**{T['Your answer:']}**")
                    st.write(row.get("student_answer", ""))
                    st.write(f"**{T['AI feedback:']}**")
                    st.markdown(row.get("ai_feedback", ""))
    except Exception as error:
        st.error(f"{T['Could not load your progress:']} {error}")


# --------------------------------------------------
# REVISION
# --------------------------------------------------
elif page == "Revision":
    st.title(f":material/replay: {T['Revision Questions']}")
    st.write(T["Review questions you have already attempted."])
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
            st.info(T["Your attempted questions will appear here after you evaluate answers."])
        else:
            for row in revision_rows:
                with st.expander(f"{row.get('topic', 'Topic')} — {row.get('question', '')}"):
                    st.write(f"**{T['Question:']}**")
                    st.write(row.get("question", ""))
                    st.write(f"**{T['Your previous answer:']}**")
                    st.write(row.get("student_answer", ""))
                    st.write(f"**{T['AI feedback:']}**")
                    st.markdown(row.get("ai_feedback", ""))
    except Exception as error:
        st.error(f"{T['Could not load revision questions:']} {error}")


# SIDEBAR LIGHT BLUE BUTTONS
st.markdown('\n<style>\n[data-testid="stSidebar"] button {\n    background-color: #EAF4FF !important;\n    color: #263B53 !important;\n    border: 1px solid #D5E8FA !important;\n    border-radius: 9px !important;\n}\n\n[data-testid="stSidebar"] button:hover {\n    background-color: #D6EAFF !important;\n    border-color: #AFCFEF !important;\n}\n\n[data-testid="stSidebar"] button p {\n    color: #263B53 !important;\n}\n</style>\n', unsafe_allow_html=True)


# ALL APP BUTTONS LIGHT BLUE
st.markdown('\n<style>\n/* Light blue style for all app buttons */\n.stButton > button {\n    background-color: #EAF4FF !important;\n    color: #263B53 !important;\n    border: 1px solid #D5E8FA !important;\n    border-radius: 9px !important;\n    font-weight: 500 !important;\n}\n\n.stButton > button p,\n.stButton > button span {\n    color: #263B53 !important;\n}\n\n.stButton > button:hover {\n    background-color: #D6EAFF !important;\n    border-color: #AFCFEF !important;\n    color: #263B53 !important;\n}\n</style>\n', unsafe_allow_html=True)


# CREATE ACCOUNT BUTTON LIGHT BLUE
st.markdown("""
<style>
div[data-testid="stButton"]:has(button[kind="secondary"]) button:has(+ span) {
    background-color: #EAF4FF !important;
}
div.st-key-create_account_button button,
div[class*="st-key-create_account_button"] button {
    background: #EAF4FF !important;
    background-color: #EAF4FF !important;
    color: #263B53 !important;
    border: 1px solid #D5E8FA !important;
    border-radius: 9px !important;
    font-weight: 500 !important;
}
div.st-key-create_account_button button p,
div[class*="st-key-create_account_button"] button p {
    color: #263B53 !important;
}
div.st-key-create_account_button button:hover,
div[class*="st-key-create_account_button"] button:hover {
    background: #D6EAFF !important;
    background-color: #D6EAFF !important;
    border-color: #AFCFEF !important;
}
</style>
""", unsafe_allow_html=True)


# LOGIN CREATE ACCOUNT BUTTON - MATCH SIDEBAR
st.markdown("""
<style>
div[data-testid="stButton"] button[data-testid="stBaseButton-secondary"] {
    background: #EAF4FF !important;
    background-color: #EAF4FF !important;
    color: #263B53 !important;
    border: 1px solid #D5E8FA !important;
    border-radius: 9px !important;
}
div[data-testid="stButton"] button[data-testid="stBaseButton-secondary"]:hover {
    background: #D6EAFF !important;
    background-color: #D6EAFF !important;
    border-color: #AFCFEF !important;
}
</style>
""", unsafe_allow_html=True)


# FINAL CREATE ACCOUNT BUTTON STYLE
st.markdown("""
<style>
div.st-key-create_account_box div[data-testid="stButton"] button {
    background: #EAF4FF !important;
    background-color: #EAF4FF !important;
    color: #263B53 !important;
    border: 1px solid #D5E8FA !important;
    border-radius: 9px !important;
}
div.st-key-create_account_box div[data-testid="stButton"] button:hover {
    background: #D6EAFF !important;
    background-color: #D6EAFF !important;
    border-color: #AFCFEF !important;
}
</style>
""", unsafe_allow_html=True)


# CREATE ACCOUNT BOX - LIGHT BLUE
st.markdown("""
<style>
.st-key-create_account_box button {
    background: #EAF4FF !important;
    background-color: #EAF4FF !important;
    background-image: none !important;
    color: #263B53 !important;
    border: 1px solid #D5E8FA !important;
    border-radius: 9px !important;
}
.st-key-create_account_box button p {
    color: #263B53 !important;
}
.st-key-create_account_box button:hover {
    background: #D6EAFF !important;
    background-color: #D6EAFF !important;
    border-color: #AFCFEF !important;
}
</style>
""", unsafe_allow_html=True)
