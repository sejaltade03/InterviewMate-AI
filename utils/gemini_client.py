import os
from pathlib import Path
import streamlit as st
from dotenv import load_dotenv
from google import genai

project_path = Path(__file__).resolve().parents[1]
load_dotenv(project_path / ".env", override=True)

try:
    api_key = st.secrets["GEMINI_API_KEY"]
except Exception:
    api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY is missing. Configure it in Streamlit Secrets.")

client = genai.Client(api_key=api_key)
MODEL_NAME = "gemini-3.5-flash-lite"

def generate_ai_response(prompt):
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt
    )
    return response.text

def evaluate_student_answer(topic, question, student_answer):
    prompt = f"""
    You are an experienced technical interviewer and interview coach.
    Topic: {topic}
    Interview Question: {question}
    Student Answer: {student_answer}

    Evaluate the student's answer fairly.
    Return these sections:
    1. Score out of 10
    2. Correctness
    3. Missing Points
    4. Suggestions
    5. Ideal Answer
    6. Interviewer Feedback

    Be supportive and do not give full marks for incomplete answers.
    """
    return generate_ai_response(prompt)
