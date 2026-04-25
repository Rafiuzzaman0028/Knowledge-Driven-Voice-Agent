import os
from openai import OpenAI
from app.retriever import find_relevant_chunk
from dotenv import load_dotenv
from app.transcript_store import get_call_state, reset_call_state, get_transcript
import json

load_dotenv()

def generate_answer(question: str, report_text: str, script_text: str, call_id: str):

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("LLM_MODEL")

    # 1. Local State & Context
    transcript = get_transcript(call_id)
    state = get_call_state(call_id)
    relevant_chunk = find_relevant_chunk(question, report_text)

    # Extract only the TONE part to prevent LLM from repeating the greeting
    try:
        if "TONE:" in script_text:
            tone_instruction = script_text.split("TONE:")[1].strip()
        else:
            tone_instruction = script_text
    except Exception:
        tone_instruction = "Professional and helpful."

    # 3. SINGLE SHOT LLM CALL (Compresses Intent, Extract, & Answer into 1 turn)
    system_prompt = f"""
You are an advanced AI Voice Assistant. You must respond ONLY with a raw JSON object.
Analyze the CONVERSATION HISTORY and the USER'S LATEST TURN.

Categorize the user's latest turn into ONE of these intents: "order_add", "order_confirm", "order_cancel", "escalation", "faq".

- If 'order_add': Extract items to the 'extracted_items' list. Draft a 'speak_reply' confirming the item.
- If 'order_confirm': 'speak_reply' should confirm their order.
- If 'order_cancel': 'speak_reply' should agree to cancel.
- If 'escalation': Choose this ONLY IF the user explicitly asks to speak to a human, manager, or representative, or if they are extremely angry. 'speak_reply' should explicitly say "Please hold while I transfer you to a human."
- If 'faq': Answer their question strictly based on the BUSINESS KNOWLEDGE. If the user's speech is unclear, confusing, or doesn't make sense (e.g., misheard speech), categorize as 'faq' and politely ask them to clarify. DO NOT makeup facts.

Follow this TONE explicitly for your 'speak_reply':
{tone_instruction}

BUSINESS KNOWLEDGE:
{relevant_chunk}

JSON STRUCTURE REQUIRED:
{{
  "intent": "string (one of the 5 allowed intents)",
  "speak_reply": "string (your natural language spoken response)",
  "extracted_items": [
     {{"name": "string", "quantity": "integer"}}
  ]
}}
"""
    
    # We send the unified prompt
    response = client.chat.completions.create(
        model=model,
        response_format={ "type": "json_object" },
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"CONVERSATION HISTORY:\n{transcript}\n\nUSER'S LATEST TURN:\n{question}"}
        ]
    )

    try:
        data = json.loads(response.choices[0].message.content)
        intent = data.get("intent", "faq").lower()
        speak = data.get("speak_reply", "I'm sorry, I encountered an error answering that.")
        items = data.get("extracted_items", [])
    except Exception as e:
        intent = "faq"
        speak = "I did not understand that."
        items = []

    # 4. State Execution based on the single LLM payload
    if intent == "escalation":
        return {"intent": "escalation", "speak": "Please hold while I transfer you.", "order": None}

    if intent == "order_cancel":
        reset_call_state(call_id)
        return {"intent": "order", "speak": speak, "order": None}

    if intent == "order_confirm":
        if state["order_draft"]:
            order_data = {"items": state["order_draft"], "confirmed": True}
            reset_call_state(call_id)
            return {"intent": "order", "speak": speak, "order": order_data}
        else:
            return {"intent": "order", "speak": "You don't have anything in your order yet. What would you like to order?", "order": None}

    if intent == "order_add":
        if items:
            state["order_draft"].extend(items)
        
        # Keep the conversation moving if they didn't finish an order
        if not speak.strip().endswith("?"):
             speak += " Would you like to confirm this order?"
             
        return {"intent": "order", "speak": speak, "order": None}

    # If it's pure FAQ or anything else
    if not speak.strip().endswith("?"):
        speak += " Is there anything else I can help you with?"

    return {"intent": "faq", "speak": speak, "order": None}
