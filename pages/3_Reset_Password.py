
import streamlit as st
from utils.supabase_client import supabase

st.set_page_config(
    page_title="Reset Password | InterviewMate AI",
    page_icon="🔐",
    layout="centered"
)

st.title("🔐 InterviewMate AI")
st.header("Reset Your Password")

# Read the token hash from the email link
token_hash = st.query_params.get("token_hash")

# Verify recovery token only once
if token_hash and "recovery_access_token" not in st.session_state:

    try:
        response = supabase.auth.verify_otp({
            "token_hash": token_hash,
            "type": "recovery"
        })

        if response.session:
            st.session_state["recovery_access_token"] = (
                response.session.access_token
            )
            st.session_state["recovery_refresh_token"] = (
                response.session.refresh_token
            )

            st.query_params.clear()
            st.rerun()

        else:
            st.error("Could not verify the recovery link.")

    except Exception as e:
        st.error(f"Recovery verification failed: {e}")


# Restore the recovery session after Streamlit reruns
if "recovery_access_token" in st.session_state:

    try:
        supabase.auth.set_session(
            st.session_state["recovery_access_token"],
            st.session_state["recovery_refresh_token"]
        )

        st.success("Recovery link verified successfully!")
        st.subheader("Create a New Password")

        with st.form("update_password_form"):

            new_password = st.text_input(
                "New Password",
                type="password"
            )

            confirm_password = st.text_input(
                "Confirm New Password",
                type="password"
            )

            submitted = st.form_submit_button("Update Password")

            if submitted:

                if not new_password or not confirm_password:
                    st.error("Please fill in both password fields.")

                elif new_password != confirm_password:
                    st.error("Passwords do not match.")

                elif len(new_password) < 8:
                    st.error("Password must contain at least 8 characters.")

                else:
                    try:
                        supabase.auth.update_user({
                            "password": new_password
                        })

                        st.success("Password updated successfully!")

                        st.session_state.pop(
                            "recovery_access_token", None
                        )
                        st.session_state.pop(
                            "recovery_refresh_token", None
                        )

                        st.info(
                            "You can now log in using your new password."
                        )

                    except Exception as e:
                        st.error(f"Password update failed: {e}")

    except Exception as e:
        st.error(f"Session restoration failed: {e}")


# Normal reset email form
else:

    st.write(
        "Enter your registered email to receive a password reset link."
    )

    with st.form("reset_password_form"):

        email = st.text_input("Registered Email Address")

        submitted = st.form_submit_button("Send Reset Link")

        if submitted:

            if not email:
                st.error("Please enter your email address.")

            else:
                try:
                    supabase.auth.reset_password_for_email(
                        email,
                        options={
                            "redirect_to": "http://localhost:8505"
                        }
                    )

                    st.success(
                        "If the account exists, a password reset email "
                        "will be sent. Check your inbox and Spam folder."
                    )

                except Exception as e:
                    st.error(f"Error: {e}")
