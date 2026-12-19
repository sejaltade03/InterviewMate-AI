
import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai

project_path = Path(__file__).resolve().parents[1]
load_dotenv(project_path / ".env", override=True)

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("Gemini API key not found in .env")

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

    Return the following sections:

    1. Score: Give a score out of 10.
    2. Correctness: Explain what is correct or incorrect.
    3. Missing Points: Mention important points missing.
    4. Suggestions: Explain how to improve the answer.
    5. Ideal Answer: Give a clear, beginner-friendly interview answer.
    6. Interviewer Feedback: Give professional feedback.

    Be supportive and do not give full marks for incomplete answers.
    """

    return generate_ai_response(prompt)
