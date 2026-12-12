import json
import os

import streamlit as st
from dotenv import load_dotenv
from groq import APIError, AuthenticationError, Groq, RateLimitError

load_dotenv()

MODEL = "openai/gpt-oss-120b"  # available on Groq's free plan

QUIZ_SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "options": {"type": "array", "items": {"type": "string"}},
                    "answer_index": {"type": "integer", "enum": [0, 1, 2, 3]},
                    "explanation": {"type": "string"},
                },
                "required": ["question", "options", "answer_index", "explanation"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["questions"],
    "additionalProperties": False,
}


def generate_quiz(api_key, topic, count, difficulty):
    """Ask Groq for a quiz and return a list of question dicts."""
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": "You write accurate multiple-choice quizzes. Every question "
                "has exactly 4 distinct options and only one correct answer. "
                "answer_index is the zero-based position of the correct option. "
                "Do not prefix options with letters or numbers.",
            },
            {
                "role": "user",
                "content": f"Create {count} {difficulty.lower()} questions about: {topic}",
            },
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "quiz", "strict": True, "schema": QUIZ_SCHEMA},
        },
        reasoning_effort="low",
        max_completion_tokens=4000,
    )
    questions = json.loads(response.choices[0].message.content)["questions"]

    # Drop anything malformed rather than showing a broken question
    valid = [q for q in questions if len(q["options"]) == 4]
    if not valid:
        raise ValueError("The model returned no usable questions.")
    return valid[:count]


# ---------- UI ----------
st.set_page_config(page_title="AI Quiz Generator", page_icon="📝")
st.title("📝 AI Quiz Generator")

api_key = os.getenv("GROQ_API_KEY")

with st.sidebar:
    st.header("Settings")
    if not api_key:
        api_key = st.text_input("Groq API key", type="password")
        st.caption("Get a free key at https://console.groq.com/keys")
    difficulty = st.selectbox("Difficulty", ["Easy", "Medium", "Hard"], index=1)
    count = st.slider("Number of questions", 3, 10, 5)

topic = st.text_input("Quiz topic", placeholder="e.g. Python basics, World War II")

if st.button("Generate quiz", type="primary"):
    if not api_key:
        st.warning("Please enter your Groq API key.")
    elif not topic.strip():
        st.warning("Please enter a topic.")
    else:
        try:
            with st.spinner("Writing your quiz..."):
                st.session_state.quiz = generate_quiz(api_key, topic.strip(), count, difficulty)
            # A new id gives the radio buttons fresh keys, clearing old answers
            st.session_state.quiz_id = st.session_state.get("quiz_id", 0) + 1
            st.session_state.submitted = False
        except AuthenticationError:
            st.error("Invalid API key.")
        except RateLimitError:
            st.error("Free plan limit reached. Wait a minute and try again.")
        except APIError as e:
            st.error(f"Groq API error: {e.message}")
        except (ValueError, KeyError, TypeError):
            st.error("Could not read the quiz. Please try again.")

if "quiz" in st.session_state:
    quiz = st.session_state.quiz

    if not st.session_state.submitted:
        with st.form("quiz_form"):
            answers = []
            for i, q in enumerate(quiz):
                st.subheader(f"Question {i + 1}")
                choice = st.radio(
                    q["question"],
                    range(4),
                    format_func=lambda j, opts=q["options"]: opts[j],
                    index=None,
                    key=f"q_{st.session_state.quiz_id}_{i}",
                )
                answers.append(choice)

            if st.form_submit_button("Submit answers"):
                if None in answers:
                    st.warning("Please answer every question.")
                else:
                    # Save a copy: widget values vanish once the form is gone
                    st.session_state.answers = answers
                    st.session_state.submitted = True
                    st.rerun()
    else:
        answers = st.session_state.answers
        score = sum(a == q["answer_index"] for a, q in zip(answers, quiz))
        st.metric("Your score", f"{score} / {len(quiz)}")

        for i, (a, q) in enumerate(zip(answers, quiz)):
            st.subheader(f"Question {i + 1}")
            st.write(q["question"])
            if a == q["answer_index"]:
                st.success(f"Correct: {q['options'][a]}")
            else:
                st.error(
                    f"Your answer: {q['options'][a]}\n\n"
                    f"Correct answer: {q['options'][q['answer_index']]}"
                )
            st.info(q["explanation"])
