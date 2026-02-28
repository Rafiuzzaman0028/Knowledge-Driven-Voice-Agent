import os
import cv2
from openai import OpenAI
from fastapi import FastAPI, UploadFile, File, Request
from dotenv import load_dotenv
from pydantic import BaseModel
import json

from app.extractor import extract_text
from app.report_generator import generate_ai_report
from app.script_generator import generate_voice_script
from app.rag_answer import generate_answer

# Twilio voice handlers
from app.voice_webhook import voice_entry, voice_process

# Call tracking
from app.transcript_store import get_transcript, clear_call
from app.call_logger import save_call_log
from app.call_summary import generate_summary
from app.transcript_store import get_transcript, clear_call, reset_call_state
from app.report_generator import extract_allowed_products

# ------------------ INIT ------------------

load_dotenv()
app = FastAPI()

os.makedirs("uploads", exist_ok=True)
os.makedirs("reports", exist_ok=True)
os.makedirs("call_logs", exist_ok=True)


# =====================================================
# DOCUMENT UPLOAD → REPORT → SCRIPT
# =====================================================

# @app.post("/upload-doc/")
# async def upload_doc(file: UploadFile = File(...)):

#     file_path = f"uploads/{file.filename}"

#     # Save uploaded file
#     with open(file_path, "wb") as f:
#         f.write(await file.read())

#     # Extract raw text
#     raw_text = extract_text(file_path)

#     # Generate AI knowledge report
#     report = generate_ai_report(raw_text)

#     # Generate voice assistant script
#     script = generate_voice_script(report)

#     # Extract allowed products
#     products = extract_allowed_products(raw_text)

#     with open("reports/current_products.json", "w", encoding="utf-8") as f:
#         json.dump(products, f)

#     # Save history versions
#     with open(f"reports/{file.filename}_report.txt", "w", encoding="utf-8") as f:
#         f.write(report)

#     with open(f"reports/{file.filename}_script.txt", "w", encoding="utf-8") as f:
#         f.write(script)

#     # Save CURRENT active config
#     with open("reports/current_report.txt", "w", encoding="utf-8") as f:
#         f.write(report)

#     with open("reports/current_script.txt", "w", encoding="utf-8") as f:
#         f.write(script)

#     return {"message": "Document processed. AI agent updated."}

from uuid import uuid4
from fastapi import Form

@app.post("/upload-doc/")
async def upload_doc(
    file: UploadFile = File(...),
    business_id: str = Form(None)
):

    # If business_id not provided → generate one
    if not business_id:
        business_id = str(uuid4())

    # Create business folder
    business_folder = f"reports/{business_id}"
    os.makedirs(business_folder, exist_ok=True)

    file_path = f"uploads/{file.filename}"

    # Save uploaded file
    with open(file_path, "wb") as f:
        f.write(await file.read())

    # Extract raw text
    raw_text = extract_text(file_path)

    # Generate AI knowledge report
    report = generate_ai_report(raw_text)

    # Generate voice assistant script
    script = generate_voice_script(report)

    # Extract allowed products
    products = extract_allowed_products(raw_text)

    # Save inside business folder
    with open(f"{business_folder}/report.txt", "w", encoding="utf-8") as f:
        f.write(report)

    with open(f"{business_folder}/script.txt", "w", encoding="utf-8") as f:
        f.write(script)

    with open(f"{business_folder}/products.json", "w", encoding="utf-8") as f:
        json.dump(products, f)

    return {
        "message": "Document processed. AI agent updated.",
        "business_id": business_id
    }

# =====================================================
# RAG QUESTION ANSWERING
# =====================================================

# class Question(BaseModel):
#     question: str
class Question(BaseModel):
    question: str
    business_id: str

# @app.post("/ask/")
# async def ask_question(data: Question):

#     answer = generate_answer(
#         data.question,
#         "reports/current_report.txt",
#         "reports/current_script.txt"
#     )

#     return {"answer": answer}

@app.post("/ask/")
async def ask_question(data: Question):

    # result = generate_answer(
    #     data.question,
    #     "reports/current_report.txt",
    #     "reports/current_script.txt",
    #     "test_call"
    # )
    business_folder = f"reports/{data.business_id}"
    # Create isolated call_id per business
    call_id = f"test_call_{data.business_id}"
    
    result = generate_answer(
        data.question,
        f"{business_folder}/report.txt",
        f"{business_folder}/script.txt",
        call_id,
        data.business_id
    )

    return {"answer": result["speak"]}

# =====================================================
# TWILIO VOICE WEBHOOKS
# =====================================================

@app.post("/voice")
async def voice(request: Request):
    return await voice_entry(request)


@app.post("/voice-process")
async def voice_process_route(request: Request):
    return await voice_process(request)


# =====================================================
# CALL END → SAVE LOG + SUMMARY
# =====================================================

@app.post("/call-end")
async def call_end(request: Request):

    form = await request.form()
    call_id = form.get("CallSid")

    transcript = get_transcript(call_id)

    # Save transcript file
    save_call_log(call_id, transcript)

    # Generate AI summary
    summary = generate_summary(call_id, transcript)

    # Clear memory
    clear_call(call_id)
    reset_call_state(call_id)

    return {"status": "saved", "summary": summary}


# LIVE TRANSCRIPT VIEW
@app.get("/live-transcript/{call_id}")
async def live_transcript(call_id: str):
    return {"transcript": get_transcript(call_id)}
