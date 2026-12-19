import json
import re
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
        background: #10182B;
        color: white;
    }
    [data-testid="stSidebar"] {
        background: #172239;
    }
    h1, h2, h3, p, label {
        color: white !important;
    }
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
    }
    </style>
    """,
    unsafe_allow_html=True
)


# --------------------------------------------------
# SESSION STATE
# --------------------------------------------------
defaults = {
    "logged_in": False,
    "student_email": "",
    "student_id": "",
    "practice_topics": [],
    "selected_topics": [],
    "generated_questions": [],
    "current_question": 0,
    "answer_feedback": {},
    "start_error": False,
    "main_menu": "Dashboard",
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# --------------------------------------------------
# LOGIN
# --------------------------------------------------
if not st.session_state.logged_in:
    st.title("🧠 InterviewMate AI")
    st.header("Student Login")
    st.write("Welcome back! Login to continue your interview preparation.")

    with st.form("student_login"):
        email = st.text_input("Email Address")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Login")

    if submitted:
        if not email.strip() or not password:
            st.error("Please enter email and password.")
        else:
            try:
                response = supabase.auth.sign_in_with_password(
                    {"email": email.strip(), "password": password}
                )

                if response.user:
                    st.session_state.logged_in = True
                    st.session_state.student_email = response.user.email
                    st.session_state.student_id = response.user.id
                    st.session_state.main_menu = "Dashboard"
                    st.success("Login successful!")
                    st.rerun()
                else:
                    st.error("Login failed. Please check your details.")

            except Exception as e:
                st.error(f"Login failed: {e}")

    st.stop()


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
        st.session_state.main_menu = "Practice"
    else:
        st.session_state.start_error = True


# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------
with st.sidebar:
    st.title("🧠 InterviewMate AI")
    st.caption("AI Interview Learning Platform")
    st.divider()

    page = st.radio(
        "MAIN MENU",
        ["Dashboard", "Practice", "My Progress", "Revision"],
        key="main_menu"
    )

    st.divider()
    st.subheader("👤 Student Profile")
    st.write(st.session_state.student_email)

    if st.button("Logout"):
        st.session_state.logged_in = False
        st.session_state.student_email = ""
        st.session_state.student_id = ""
        st.session_state.practice_topics = []
        st.session_state.generated_questions = []
        st.session_state.current_question = 0
        st.session_state.answer_feedback = {}
        st.rerun()


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------
if page == "Dashboard":
    st.title("Welcome Back! 👋")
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

    col1, col2, col3, col4 = st.columns(4)
    metrics = [
        (str(question_count), "Questions Generated"),
        (str(practiced_count), "Answers Evaluated"),
        ("AI", "Instant Feedback"),
        ("6", "Practice Topics"),
    ]

    for col, (value, label) in zip([col1, col2, col3, col4], metrics):
        with col:
            st.markdown(
                f"""
                <div class="metric-card">
                    <h2>{value}</h2>
                    <p>{label}</p>
                </div>
                """,
                unsafe_allow_html=True
            )

    st.divider()
    st.subheader("📚 Choose Your Interview Topics")

    topics = [
        ("🐍", "Python"),
        ("🗄️", "SQL"),
        ("🤖", "Machine Learning"),
        ("✨", "Generative AI"),
        ("🌳", "Data Structures"),
        ("👔", "HR Questions"),
    ]

    selected_topics = []

    for row in range(3):
        cols = st.columns(2)

        for col, (emoji, name) in zip(cols, topics[row * 2:row * 2 + 2]):
            with col:
                st.markdown(
                    f"""
                    <div class="topic-card">
                        <h2>{emoji}</h2>
                        <h3>{name}</h3>
                        <p>Practice interview questions</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

                if st.checkbox(
                    f"Select {name}",
                    value=name in st.session_state.selected_topics,
                    key=f"topic_{name}"
                ):
                    selected_topics.append(name)

    st.session_state.selected_topics = selected_topics

    st.divider()
    st.button(
        "🚀 Start Interview Practice",
        on_click=start_practice
    )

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
                    row.get("question", "") for row in history
                    if row.get("question")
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
7. Return ONLY a valid JSON array. Do not add markdown fences or explanations.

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

                    for question_item in questions:
                        if not isinstance(question_item, dict):
                            raise ValueError("The AI returned an invalid question format.")

                        topic_name = question_item.get("topic", "").strip()
                        question_text = question_item.get("question", "").strip()

                        if not topic_name or not question_text:
                            raise ValueError("A question is missing its topic or question text.")

                        if topic_name not in allowed_topics:
                            raise ValueError(
                                f"AI returned an unselected topic: {topic_name}"
                            )

                    for question_item in questions:
                        supabase.table("question_history").insert({
                            "student_id": student_id,
                            "topic": question_item["topic"],
                            "question": question_item["question"],
                            "difficulty": "Easy"
                        }).execute()

                st.session_state.generated_questions = questions
                st.session_state.current_question = 0
                st.session_state.answer_feedback = {}
                st.success("5 new questions generated!")
                st.rerun()

            except Exception as e:
                st.error(f"Question generation failed: {e}")

        # DISPLAY GENERATED QUESTIONS OUTSIDE THE BUTTON BLOCK
        questions = st.session_state.generated_questions

        if questions:
            total = len(questions)
            current = st.session_state.current_question

            if current < total:
                question_item = questions[current]

                st.progress((current + 1) / total)
                st.caption(f"Question {current + 1} of {total}")
                st.subheader(question_item["topic"])
                st.markdown(f"### {question_item['question']}")

                answer = st.text_area(
                    "✍️ Type your answer here:",
                    key=f"answer_{current}",
                    height=150,
                    placeholder="Write your interview answer..."
                )

                if st.button(
                    "🤖 Evaluate My Answer",
                    key=f"evaluate_{current}"
                ):
                    if not answer.strip():
                        st.warning("Please write your answer first.")
                    else:
                        try:
                            with st.spinner("AI is evaluating your answer..."):
                                feedback = evaluate_student_answer(
                                    question_item["topic"],
                                    question_item["question"],
                                    answer.strip()
                                )

                                supabase.table("student_answers").insert({
                                    "student_id": student_id,
                                    "topic": question_item["topic"],
                                    "question": question_item["question"],
                                    "student_answer": answer.strip(),
                                    "ai_feedback": feedback
                                }).execute()

                            st.session_state.answer_feedback[current] = feedback
                            st.success("Your answer and AI feedback have been saved!")
                            st.rerun()

                        except Exception as e:
                            st.error(f"Evaluation failed: {e}")

                if current in st.session_state.answer_feedback:
                    st.divider()
                    st.subheader("📊 AI Evaluation")
                    st.markdown(st.session_state.answer_feedback[current])

                    if current < total - 1:
                        if st.button(
                            "➡️ Next Question",
                            key=f"next_{current}"
                        ):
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
            for answer_row in answers:
                topic_name = answer_row.get("topic", "Other")
                topic_counts[topic_name] = topic_counts.get(topic_name, 0) + 1

            st.subheader("Practice by Topic")
            for topic_name, count in topic_counts.items():
                st.write(f"**{topic_name}:** {count} answers")

            st.divider()
            st.subheader("Recent Practice")
            for index, answer_row in enumerate(answers):
                with st.expander(
                    f"{answer_row.get('topic', 'Topic')} — {answer_row.get('question', '')}"
                ):
                    st.write("**Your answer:**")
                    st.write(answer_row.get("student_answer", ""))
                    st.write("**AI feedback:**")
                    st.markdown(answer_row.get("ai_feedback", ""))

    except Exception as e:
		
        st.error(f"Could not load your progress: {e}")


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
            for index, row in enumerate(revision_rows):
                with st.expander(
                    f"{row.get('topic', 'Topic')} — {row.get('question', '')}"
                ):
                    st.write("**Question:**")
                    st.write(row.get("question", ""))
                    st.write("**Your previous answer:**")
                    st.write(row.get("student_answer", ""))
                    st.write("**AI feedback:**")
                    st.markdown(row.get("ai_feedback", ""))

    except Exception as e:
        st.error(f"Could not load revision questions: {e}")
