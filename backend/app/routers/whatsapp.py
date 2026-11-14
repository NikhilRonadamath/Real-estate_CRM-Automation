from urllib.parse import parse_qs
from xml.sax.saxutils import escape

from fastapi import APIRouter, Request
from fastapi.responses import Response

from app.ai.conversation_agent import generate_conversation_reply
from app.ai.lead_analyzer import analyze_lead
from app.services.conversation_service import (
    find_lead_by_phone,
    get_conversation_history,
    save_message,
)
from app.services.lead_query_service import save_lead_ai_analysis


router = APIRouter(
    prefix="/api/whatsapp",
    tags=["WhatsApp"],
)


@router.post("/webhook")
async def whatsapp_webhook(request: Request):
    """
    Receive incoming WhatsApp messages from Twilio.

    Flow:
    1. Receive customer message.
    2. Find the associated lead.
    3. Save the customer message.
    4. Load conversation history.
    5. Analyze the lead using the LLM.
    6. Save the AI analysis to Firestore.
    7. Generate a natural AI reply.
    8. Save the AI reply.
    9. Return the reply to Twilio as TwiML.
    """

    # Get incoming data from Twilio.
    raw_body = await request.body()
    form_data = parse_qs(raw_body.decode("utf-8"))

    sender = form_data.get("From", [""])[0]
    incoming_message = form_data.get("Body", [""])[0]
    message_sid = form_data.get("MessageSid", [""])[0]

    print("\nIncoming WhatsApp message")
    print("Sender:", sender)
    print("Message:", incoming_message)
    print("Message SID:", message_sid)

    # Find the lead associated with this WhatsApp number.
    lead = find_lead_by_phone(sender)

    if lead:
        lead_id = lead["lead_id"]

        try:
            # -------------------------------------------------
            # STEP 1: Save the customer's incoming message
            # -------------------------------------------------
            save_message(
                lead_id=lead_id,
                phone=sender,
                sender="customer",
                message=incoming_message,
            )

            # -------------------------------------------------
            # STEP 2: Get the complete conversation history
            # -------------------------------------------------
            conversation_history = get_conversation_history(
                lead_id
            )

            print(
                f"Conversation history loaded: "
                f"{len(conversation_history)} messages"
            )

            # -------------------------------------------------
            # STEP 3: Analyze the lead using form + conversation
            # -------------------------------------------------
            analysis = analyze_lead(
                lead,
                conversation_history,
            )

            analysis_data = analysis.model_dump(
                mode="json"
            )

            # -------------------------------------------------
            # STEP 4: Save AI analysis and update CRM fields
            # -------------------------------------------------
            save_lead_ai_analysis(
                lead_id,
                analysis_data,
            )

            print(
                f"AI analysis updated successfully "
                f"for lead {lead_id}"
            )

            print(
                "AI seller intent:",
                analysis_data.get("seller_intent"),
            )

            print(
                "AI recommended action:",
                analysis_data.get("recommended_action"),
            )

            # -------------------------------------------------
            # STEP 5: Generate an actual conversational reply
            # -------------------------------------------------
            reply_text = generate_conversation_reply(
                lead=lead,
                conversation_history=conversation_history,
                ai_analysis=analysis_data,
            )

            print(
                f"AI WhatsApp reply generated: {reply_text}"
            )

        except Exception as error:
            print(
                f"WhatsApp AI processing failed "
                f"for {lead_id}: {error}"
            )

            # The webhook should still respond even if the AI fails.
            reply_text = (
                "Thanks for sharing those details. "
                "We have received your response and our team "
                "will review it shortly."
            )

        # -------------------------------------------------
        # STEP 6: Save the AI's outgoing message
        # -------------------------------------------------
        save_message(
            lead_id=lead_id,
            phone=sender,
            sender="ai",
            message=reply_text,
        )

    else:
        print(
            f"No lead found for WhatsApp number: {sender}"
        )

        reply_text = (
            "Hello! We could not find your lead information. "
            "Please submit the property form first."
        )

    # -------------------------------------------------
    # STEP 7: Send the response back to Twilio as TwiML
    # -------------------------------------------------
    twiml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f"<Message><Body>{escape(reply_text)}</Body></Message>"
        "</Response>"
    )

    return Response(
        content=twiml,
        media_type="application/xml",
    )