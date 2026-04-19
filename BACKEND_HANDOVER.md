# SaaS Backend Handover & API Guide

## 📡 System Overview
This repository contains the **AI Core Microservice**. It is designed to sit between Twilio and OpenAI. Rather than relying on hard-coded IVR trees ("Press 1 for Sales"), it uses **Conversational RAG (Retrieval-Augmented Generation)** to dynamically determine the user's intent. 

The AI is functionally complete, but it is currently operating as a "Single-Tenant Prototype" using local `.txt` file storage. To prepare this for a production SaaS environment, you must attach this AI Engine to a primary Database (e.g., PostgreSQL, MongoDB) to enable multi-tenancy and persistent data storage.

---

## 🛠️ Step 1: Replace Local File I/O with Database Queries
Right now, the AI reads business rules from hardcoded local files (`reports/current_report.txt` and `reports/current_script.txt`). 

**Your Task:**
In `app/voice_webhook.py` (and `app/rag_answer.py`), intercept the incoming Twilio payload. Use the `To` phone number (the Twilio Business Number being dialed) to query your database. 
- You must dynamically pass that specific business's `report_text` (Knowledge Base) and `script_text` (Tone/Greeting) into the AI functions instead of reading the local files on disk. This makes the system infinitely Multi-Tenant.

## 🛍️ Step 2: Capture the Final Order JSON
When a customer confirms their order, the AI mathematically extracts the requested items and outputs a clean JSON dictionary (e.g. `{"items": [{"name": "parcel", "quantity": 1}], "confirmed": True}`).

**Your Task:**
1. Open `app/voice_webhook.py` and scroll down to the `Order Confirmation Handling` section (around line 112).
2. You will see `print("FINAL ORDER JSON:", result["order"])`. 
3. Replace this `print` statement with your own logic to securely save that JSON payload to your database (e.g., `db.insert_order(business_id, caller_phone, result["order"])`).

## 📞 Step 3: Dynamic Call Escalation (Transfers)
If the customer asks to speak to a real person, the AI generates an `"escalation"` intent.

**Your Task:**
1. Open `app/voice_webhook.py` and scroll to the `Escalation Handling` section.
2. Currently, it pulls `transfer_number = os.getenv("TRANSFER_NUMBER")`.
3. You must replace this with a database lookup that finds the assigned "Manager Phone Number" for the specific business being called, allowing dynamic call-routing across hundreds of businesses.

## 📝 Step 4: Transcript Logging Data
During the call, the entire conversation is cached in server RAM (`app/transcript_store.py`). Once the caller hangs up, Twilio hits the `/call-end` Webhook.

**Your Task:**
1. Open `app/main.py` and locate the `@app.post("/call-end")` endpoint.
2. Currently, it writes the transcript to a `.txt` file inside the `call_logs/` folder.
3. Replace this file-writer with a database query that permanently saves the Call Log tied to the specific customer and business ID for historical analytics.

---

## 🔌 API Endpoints
If this AI microservice is deployed as its own isolated container, here are the core endpoints you will interface with:

### 1. `POST /upload-doc/`
- **Purpose:** Ingests a raw `.pdf` or `.txt` business document via `multipart/form-data`.
- **Backend Flow:** Whenever a business uploads a new menu or FAQ on your SaaS dashboard, stream the file to this endpoint so the AI automatically creates the system prompts (`report` and `script`).

### 2. `POST /voice`
- **Purpose:** The Twilio Entry Webhook.
- **Backend Flow:** All Twilio Phone Numbers must be configured to point their **"A Call Comes In"** webhook URL to this endpoint.

### 3. `POST /voice-process`
- **Purpose:** The Twilio Processing Webhook. 
- **Backend Flow:** Handles the ongoing conversation. The AI processes the transcript and returns Twilio TwiML `<Say>` strings.

### 4. `POST /call-end`
- **Purpose:** The Twilio Status Callback Webhook.
- **Backend Flow:** Ensure Twilio is configured to hit this URL when a call drops or hangs up, so the server can wipe the temporary RAM variables and store the logs.

### 5. `GET /live-transcript/{call_id}`
- **Purpose:** Monitor live calls.
- **Backend Flow:** Use this to build a "Monitoring Dashboard" on your SaaS frontend so business owners can view exactly what the AI and the customer are saying to each other in real-time.
