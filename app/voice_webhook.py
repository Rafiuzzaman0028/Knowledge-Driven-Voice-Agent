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


REPORT_PATH = "reports/current_report.txt"
SCRIPT_PATH = "reports/current_script.txt"


def get_greeting():
    with open(SCRIPT_PATH, "r", encoding="utf-8") as f:
        script = f.read()

    return script.split("GREETING:")[1].split("TONE:")[0].strip()


# ENTRY 

async def voice_entry(request: Request):

    vr = VoiceResponse()

    try:
        greeting_line = get_greeting()
        vr.say(greeting_line)

    except Exception as e:
        print("\n=== VOICE ENTRY ERROR ===")
        traceback.print_exc()
        vr.say("System initialization error.")

    vr.gather(
        input="speech",
        action="/voice-process",
        speechTimeout="1",
        profiling="true"
    )

    return Response(content=str(vr), media_type="text/xml")



async def voice_process(request: Request):

    vr = VoiceResponse()

    try:
        form = await request.form()

        print("\n--- Incoming Twilio Form ---")
        print(dict(form))

        user_speech = (form.get("SpeechResult") or "").strip()
        call_id = form.get("CallSid") or "unknown_call"

        if not user_speech:
            vr.say("I did not catch that. Please repeat.")
            vr.gather(
                input="speech",
                action="/voice-process",
                speechTimeout="1",
                profiling="true"
            )
            return Response(content=str(vr), media_type="text/xml")

        print("User said:", user_speech)

        add_line(call_id, "User", user_speech)

        print("Calling RAG...")


        result = generate_answer(
            user_speech,
            REPORT_PATH,
            SCRIPT_PATH,
            call_id
        )

        print("AI Result:", result)

        # Save AI spoken text
        add_line(call_id, "AI", result["speak"])

        # Speak response
        vr.say(result["speak"])

        # ---- Escalation Handling ----
        if result["intent"] == "escalation":
#            vr.dial("+1111...")
            transfer_number = os.getenv("TRANSFER_NUMBER", "+8801322158015")
            twilio_number = os.getenv("TWILIO_PHONE_NUMBER", "")
            
            # Using Twilio number as callerId to ensure it bills correctly & prevents carrier blocking
            if twilio_number:
                vr.dial(transfer_number, caller_id=twilio_number)
            else:
                vr.dial(transfer_number)
                
            return Response(content=str(vr), media_type="text/xml")

        # ---- Order Confirmation Handling ----
        if result["order"] is not None:
            print("FINAL ORDER JSON:", result["order"])
    # Here later you will send to backend API

    except Exception:
        print("\n=== VOICE PROCESS CRASH ===")
        traceback.print_exc()

        vr.say("Sorry, a system error occurred.")

    vr.gather(
        input="speech",
        action="/voice-process",
        speechTimeout="1",
        profiling="true"
    )

    return Response(content=str(vr), media_type="text/xml")
