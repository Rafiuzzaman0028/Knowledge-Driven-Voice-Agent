import os
from urllib import response
from openai import OpenAI
from dotenv import load_dotenv
import json

load_dotenv()

def generate_ai_report(raw_text: str) -> str:
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("LLM_MODEL")

    prompt = f"""
You are preparing knowledge for an AI voice agent.

From the following company document, create a SMALL, CLEAN, STRUCTURED report
that an AI agent can use to answer customer questions.

Organize into:
- Company Overview
- Services
- Pricing
- Policies
- FAQs
- Tone of speaking

Document:
{raw_text}
"""

    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}]
    )

    return response.choices[0].message.content

# def extract_allowed_products(ai_report_text: str) -> list:
#     """
#     Extract structured list of products/services the business offers.
#     Returns list of product names.
#     """

#     client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
#     model = os.getenv("LLM_MODEL")

#     prompt = f"""
# From the following business knowledge report,
# extract a clean list of products or services that customers can request/order.

# Return ONLY a JSON array of strings.
# Example:
# ["Coke", "Sprite", "Burger"]

# If the business does not sell physical products,
# return an empty list [].

# Report:
# {ai_report_text}
# """

#     response = client.chat.completions.create(
#         model=model,
#         messages=[{"role": "user", "content": prompt}]
#     )

#     try:
#         return json.loads(response.choices[0].message.content.strip())
#     except:
#         return []


def extract_allowed_products(raw_document_text: str) -> list:
    """
    Extract product names directly from raw business document text.
    """

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("LLM_MODEL")

    prompt = f"""
From the following business document text, extract ONLY the product names listed 
under sections like "Available Products", "Menu", or product bullet lists.

Return ONLY a JSON array of product names as plain strings.
Remove sizes in parentheses.

Example:
["Coca-Cola", "Sprite", "Cheese Burger"]

If no physical products exist, return [].

Document:
{raw_document_text}
"""

    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}]
    )

    # try:
    #     return json.loads(response.choices[0].message.content.strip())
    # except:
    #     return []
    
    raw_output = response.choices[0].message.content.strip()

    # Remove markdown code blocks if present
    if raw_output.startswith("```"):
        raw_output = raw_output.strip("`")
        raw_output = raw_output.replace("json", "").strip()

    # Try to isolate JSON array
    start = raw_output.find("[")
    end = raw_output.rfind("]")

    if start != -1 and end != -1:
        raw_output = raw_output[start:end+1]

    try:
        return json.loads(raw_output)
    except Exception as e:
        print("PRODUCT EXTRACTION ERROR:", e)
        print("RAW OUTPUT:", raw_output)
        return []