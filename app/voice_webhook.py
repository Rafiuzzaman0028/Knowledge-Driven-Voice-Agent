import os
from fastapi import Request
from twilio.twiml.voice_response import VoiceResponse
from fastapi.responses import Response

from app.transcript_store import add_line
from app.rag_answer import generate_answer

#for error log
import traceback
from fastapi import Request
from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse


from app.db_mock import get_tenant_by_twilio_number, insert_order

def get_greeting_from_script(script_text: str):
    if not script_text:
        return "Hello, how can I help you today?"
    try:
        return script_text.split("GREETING:")[1].split("TONE:")[0].strip()
    except Exception:
        return "Hello, how can I help you today?"


# ENTRY 

async def voice_entry(request: Request):
    vr = VoiceResponse()

    try:
        form = await request.form()
        # For inbound calls, "To" is the Twilio number. For outbound tests, "From" is the Twilio number.
        to_number = form.get("To", "")
        from_number = form.get("From", "")
        
        tenant = get_tenant_by_twilio_number(to_number) or get_tenant_by_twilio_number(from_number)
        
        if tenant:
            greeting_line = get_greeting_from_script(tenant["script_text"])
        else:
            greeting_line = "Welcome! I am unable to locate the business profile for this number."
            
        gather = vr.gather(
            input="speech",
            action="/voice-process",
            speechTimeout="1",
            bargeIn=True,
            profiling="true"
        )
        gather.say(greeting_line)

    except Exception as e:
        print("\n=== VOICE ENTRY ERROR ===")
        traceback.print_exc()
        vr.say("System initialization error.")

    return Response(content=str(vr), media_type="text/xml")



async def voice_process(request: Request):

    vr = VoiceResponse()

    try:
        form = await request.form()

        print("\n--- Incoming Twilio Form ---")
        print(dict(form))

        user_speech = (form.get("SpeechResult") or "").strip()
        call_id = form.get("CallSid") or "unknown_call"
        to_number = form.get("To", "")
        from_number = form.get("From", "Unknown")
        
        # Determine which number is the Twilio Business number and which is the Caller
        tenant = get_tenant_by_twilio_number(to_number) or get_tenant_by_twilio_number(from_number)
        caller_phone = from_number if get_tenant_by_twilio_number(to_number) else to_number
        twilio_number = to_number if get_tenant_by_twilio_number(to_number) else from_number

        if not tenant:
            vr.say("Business profile not found. Please contact support.")
            return Response(content=str(vr), media_type="text/xml")

        if not user_speech:
            gather = vr.gather(
                input="speech",
                action="/voice-process",
                speechTimeout="1",
                bargeIn=True,
                profiling="true"
            )
            gather.say("I did not catch that. Please repeat.")
            return Response(content=str(vr), media_type="text/xml")

        print("User said:", user_speech)
        print("Calling RAG...")

        result = generate_answer(
            user_speech,
            tenant["report_text"],
            tenant["script_text"],
            call_id
        )

        print("AI Result:", result)

        # Save AI spoken text
        add_line(call_id, "AI", result["speak"])

        # ---- Escalation Handling ----
        if result["intent"] == "escalation":
            vr.say(result["speak"])
            transfer_number = tenant.get("manager_phone", os.getenv("TRANSFER_NUMBER", "+1234567890"))
            
            # Using Twilio number as callerId to ensure it bills correctly & prevents carrier blocking
            if twilio_number:
                vr.dial(transfer_number, caller_id=twilio_number)
            else:
                vr.dial(transfer_number)
                
            return Response(content=str(vr), media_type="text/xml")

        # ---- Order Confirmation Handling ----
        if result.get("order") is not None:
            print("FINAL ORDER JSON:", result["order"])
            # Save to backend database mock
            insert_order(tenant["tenant_id"], caller_phone, call_id, result["order"])
            
        # Speak response WITH Barge-In
        gather = vr.gather(
            input="speech",
            action="/voice-process",
            speechTimeout="1",
            bargeIn=True,
            profiling="true"
        )
        gather.say(result["speak"])
        
    except Exception:
        print("\n=== VOICE PROCESS CRASH ===")
        traceback.print_exc()

        gather = vr.gather(
            input="speech",
            action="/voice-process",
            speechTimeout="1",
            bargeIn=True,
            profiling="true"
        )
        gather.say("Sorry, a system error occurred.")

    return Response(content=str(vr), media_type="text/xml")
