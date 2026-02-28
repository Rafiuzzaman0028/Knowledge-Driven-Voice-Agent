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

def merge_items(existing_items, new_items):
    merged = {item["name"].lower(): item for item in existing_items}

    for item in new_items:
        name = item["name"].lower()
        qty = int(item.get("quantity", 0))

        # Quantity validation
        if qty <= 0:
            continue

        if name in merged:
            merged[name]["quantity"] += qty
        else:
            merged[name] = {
                "name": item["name"],
                "quantity": qty
            }

    return list(merged.values())

def extract_order_items(client, model, question):
    extraction_prompt = f"""
You are extracting structured order data.

Return ONLY valid JSON.
No explanation.
No extra text.
No markdown.

Format exactly like:
[
  {{"name": "item name", "quantity": number}}
]

If no items found, return:
[]

Sentence:
{question}
"""

    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": extraction_prompt}]
    )

    raw_output = response.choices[0].message.content.strip()

    try:
        return json.loads(raw_output)
    except:
        return None

# def load_allowed_products():
#     try:
#         with open("reports/current_products.json", "r", encoding="utf-8") as f:
#             return json.load(f)
#     except:
#         return []

def load_allowed_products(business_id):
    try:
        with open(f"reports/{business_id}/products.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return []

# def generate_answer(question: str, report_path: str, script_path: str, call_id: str):
def generate_answer(
    question: str,
    report_path: str,
    script_path: str,
    call_id: str,
    business_id: str
):
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("LLM_MODEL")

    with open(report_path, "r", encoding="utf-8") as f:
        report_text = f.read()

    with open(script_path, "r", encoding="utf-8") as f:
        script_text = f.read()

    state = get_call_state(call_id)

    # -------------------------
    # 1️⃣ Handle confirmation FIRST (state-based)
    # -------------------------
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

    # -------------------------
    # 2️⃣ Handle cancellation FIRST (state-based)
    # -------------------------
    if is_cancellation(question) and state["order_draft"]:
        reset_call_state(call_id)

        return {
            "intent": "order",
            "speak": "Your order has been canceled. Is there anything else I can help you with?",
            "order": None
        }

    # -------------------------
    # 3️⃣ Detect intent
    # -------------------------
    intent = detect_intent(client, model, question)

    # -------------------------
    # 4️⃣ Escalation
    # -------------------------
    if intent == "escalation":
        return {
            "intent": "escalation",
            "speak": "Please hold while I transfer you to a human representative.",
            "order": None
        }

    # -------------------------
    # 5️⃣ Order Flow
    # -------------------------
    if intent == "order":

        items = extract_order_items(client, model, question)

        if items is None:
            items = extract_order_items(client, model, question)

        if not items:
            return {
                "intent": "order",
                "speak": "I couldn't clearly understand the items. Could you please repeat your order?",
                "order": None
            }

        # state["order_draft"].extend(items)
        # state["order_draft"] = merge_items(state["order_draft"], items)

        # allowed_products = load_allowed_products()
        allowed_products = load_allowed_products(business_id)

        # If business has defined products
        if allowed_products:
            valid_items = []
            invalid_items = []

            for item in items:
                if item["name"].lower() in [p.lower() for p in allowed_products]:
                    valid_items.append(item)
                else:
                    invalid_items.append(item["name"])

            if invalid_items:
                return {
                    "intent": "order",
                    "speak": f"Sorry, we do not offer {', '.join(invalid_items)}. Please choose from our available services.",
                    "order": None
                }

            items = valid_items

        state["order_draft"] = merge_items(state["order_draft"], items)

        draft_summary = ", ".join(
            [f"{i['quantity']} {i['name']}" for i in state["order_draft"]]
        )

        return {
            "intent": "order",
            "speak": f"You have ordered {draft_summary}. Would you like to confirm this order?",
            "order": None
        }

    # -------------------------
    # 6️⃣ FAQ / General
    # -------------------------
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

# def generate_answer(question: str, report_path: str, script_path: str, call_id: str):

#     client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
#     model = os.getenv("LLM_MODEL")

#     with open(report_path, "r", encoding="utf-8") as f:
#         report_text = f.read()

#     with open(script_path, "r", encoding="utf-8") as f:
#         script_text = f.read()

#     # -------- Intent Detection --------
#     # intent = detect_intent(client, model, question)
#     # state = get_call_state(call_id)

#     # # -------- Escalation --------
#     # if intent == "escalation":
#     #     return {
#     #         "intent": "escalation",
#     #         "speak": "Please hold while I transfer you to a human representative.",
#     #         "order": None
#     #     }

#     # # -------- Order Flow --------
#     # if intent == "order":

#     #     # Cancellation
#     #     if is_cancellation(question):
#     #         reset_call_state(call_id)
#     #         return {
#     #             "intent": "order",
#     #             "speak": "Your order has been canceled. Is there anything else I can help you with?",
#     #             "order": None
#     #         }

#         # Confirmation

#         state = get_call_state(call_id)

#         #  FIRST: Handle confirmation globally
#         if is_confirmation(question) and state["order_draft"]:
#             order_data = {
#                 "items": state["order_draft"],
#                 "confirmed": True
#             }

#             reset_call_state(call_id)

#             return {
#                 "intent": "order",
#                 "speak": "Your order has been confirmed. Thank you.",
#                 "order": order_data
#             }

#         #   SECOND: Handle cancellation globally
#         if is_cancellation(question) and state["order_draft"]:
#             reset_call_state(call_id)
#             return {
#                 "intent": "order",
#                 "speak": "Your order has been canceled. Is there anything else I can help you with?",
#                 "order": None
#             }

#         # THEN detect intent
#         intent = detect_intent(client, model, question)

#         if is_confirmation(question) and state["order_draft"]:
#             order_data = {
#                 "items": state["order_draft"],
#                 "confirmed": True
#             }

#             reset_call_state(call_id)

#             return {
#                 "intent": "order",
#                 "speak": "Your order has been confirmed. Thank you.",
#                 "order": order_data
#             }

#         # Extract items
# #         extraction_prompt = f"""
# # Extract ordered items from this sentence.
# # Return JSON list like:
# # [
# #   {{"name": "item name", "quantity": number}}
# # ]

# # Sentence:
# # {question}
# # """

# #         extraction = client.chat.completions.create(
# #             model=model,
# #             messages=[{"role": "user", "content": extraction_prompt}]
# #         ).choices[0].message.content

# #         try:
# #             items = json.loads(extraction)
# #             state["order_draft"].extend(items)
# #         except:
# #             pass

#         items = extract_order_items(client, model, question)

#         # If extraction failed
#         if items is None:
#             # Retry once
#             items = extract_order_items(client, model, question)

#         # If still failed or empty
#         if not items:
#             return {
#                 "intent": "order",
#                 "speak": "I couldn't clearly understand the items. Could you please repeat your order?",
#                 "order": None
#             }

#         # Valid items found
#         state["order_draft"].extend(items)

#         draft_summary = ", ".join(
#             [f"{i['quantity']} {i['name']}" for i in state["order_draft"]]
#         )

#         return {
#             "intent": "order",
#             "speak": f"You have ordered {draft_summary}. Would you like to confirm this order?",
#             "order": None
#         }

#     # -------- FAQ / General Flow --------
#     relevant_chunk = find_relevant_chunk(question, report_text)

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

#     answer += " Is there anything else I can help you with?"

#     return {
#         "intent": intent,
#         "speak": answer,
#         "order": None
#     }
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