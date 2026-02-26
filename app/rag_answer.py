import os
from openai import OpenAI
from app.retriever import find_relevant_chunk
from dotenv import load_dotenv
from app.transcript_store import get_call_state, reset_call_state
import json

load_dotenv()

### detect_intent function to classify user intent into categories (order, faq, general, escalation)

def detect_intent(client, model, user_input):
    prompt = f"""
Classify the user's intent into one of:
order
faq
general
escalation

User input:
{user_input}

Return ONLY the label.
"""
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}]
    )

    return response.choices[0].message.content.strip().lower()
####

#### HELPER FUNCTIONS FOR ORDER FLOW
def is_confirmation(text):
    keywords = ["confirm", "place the order", "that's correct", "proceed"]
    return any(k in text.lower() for k in keywords)

def is_cancellation(text):
    keywords = ["cancel", "remove", "never mind"]
    return any(k in text.lower() for k in keywords)
####

def generate_answer(question: str, report_path: str, script_path: str, call_id: str):

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("LLM_MODEL")

    with open(report_path, "r", encoding="utf-8") as f:
        report_text = f.read()

    with open(script_path, "r", encoding="utf-8") as f:
        script_text = f.read()

    # -------- Intent Detection --------
    intent = detect_intent(client, model, question)
    state = get_call_state(call_id)

    # -------- Escalation --------
    if intent == "escalation":
        return {
            "intent": "escalation",
            "speak": "Please hold while I transfer you to a human representative.",
            "order": None
        }

    # -------- Order Flow --------
    if intent == "order":

        # Cancellation
        if is_cancellation(question):
            reset_call_state(call_id)
            return {
                "intent": "order",
                "speak": "Your order has been canceled. Is there anything else I can help you with?",
                "order": None
            }

        # Confirmation
        if is_confirmation(question) and state["order_draft"]:
            order_data = {
                "items": state["order_draft"],
                "confirmed": True
            }

            reset_call_state(call_id)

            return {
                "intent": "order",
                "speak": "Your order has been confirmed. Thank you.",
                "order": order_data
            }

        # Extract items
        extraction_prompt = f"""
Extract ordered items from this sentence.
Return JSON list like:
[
  {{"name": "item name", "quantity": number}}
]

Sentence:
{question}
"""

        extraction = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": extraction_prompt}]
        ).choices[0].message.content

        try:
            items = json.loads(extraction)
            state["order_draft"].extend(items)
        except:
            pass

        draft_summary = ", ".join(
            [f"{i['quantity']} {i['name']}" for i in state["order_draft"]]
        )

        return {
            "intent": "order",
            "speak": f"You have ordered {draft_summary}. Would you like to confirm this order?",
            "order": None
        }

    # -------- FAQ / General Flow --------
    relevant_chunk = find_relevant_chunk(question, report_text)

    answer_prompt = f"""
Follow this greeting and tone:
{script_text}

Answer ONLY using this knowledge:
{relevant_chunk}

Question:
{question}
"""

    answer = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": answer_prompt}]
    ).choices[0].message.content

    answer += " Is there anything else I can help you with?"

    return {
        "intent": intent,
        "speak": answer,
        "order": None
    }
#def generate_answer(question: str, report_path: str, script_path: str) -> str:
#     client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
#     model = os.getenv("LLM_MODEL")

#     with open(report_path, "r", encoding="utf-8") as f:
#         report_text = f.read()

#     with open(script_path, "r", encoding="utf-8") as f:
#         script_text = f.read()

# #     # Retrieve most relevant part of the report
# #     relevant_chunk = find_relevant_chunk(question, report_text)

# #     prompt = f"""
# # You are a customer support voice assistant.

# # Follow this greeting and tone exactly:
# # {script_text}

# # You MUST answer using ONLY the information written in the KNOWLEDGE section.
# # Do NOT add explanations.
# # Do NOT infer anything.
# # Do NOT rephrase meaning.

# # If the knowledge does not contain the answer, say:
# # "Let me check that for you."

# # KNOWLEDGE:
# # {relevant_chunk}

# # QUESTION:
# # {question}
# # """

# #     response = client.chat.completions.create(
# #         model=model,
# #         messages=[{"role": "user", "content": prompt}]
# #     )

# #     return response.choices[0].message.content


#     # Retrieve relevant section
#     relevant_chunk = find_relevant_chunk(question, report_text)

#     # Ask GPT if clarification is needed
#     check_prompt = f"""
# You are checking if a customer question is ambiguous.

# Knowledge:
# {relevant_chunk}

# Question:
# {question}

# If the question could refer to multiple different things in the knowledge,
# reply ONLY with:
# CLARIFY

# Otherwise reply ONLY with:
# CLEAR
# """

#     check = client.chat.completions.create(
#         model=model,
#         messages=[{"role": "user", "content": check_prompt}]
#     ).choices[0].message.content.strip()

#     # If ambiguous → ask clarification
#     if "CLARIFY" in check:
#         clarify_prompt = f"""
# Using the knowledge below, ask a short clarification question to the customer.

# Knowledge:
# {relevant_chunk}

# Original Question:
# {question}
# """

#         clarification = client.chat.completions.create(
#             model=model,
#             messages=[{"role": "user", "content": clarify_prompt}]
#         ).choices[0].message.content

#         return clarification

#     # Step 3: If clear → answer normally
#     answer_prompt = f"""
# Follow this greeting and tone:
# {script_text}

# Answer ONLY using this knowledge:
# {relevant_chunk}

# Question:
# {question}
# """

#     answer = client.chat.completions.create(
#         model=model,
#         messages=[{"role": "user", "content": answer_prompt}]
#     ).choices[0].message.content

#     return answer