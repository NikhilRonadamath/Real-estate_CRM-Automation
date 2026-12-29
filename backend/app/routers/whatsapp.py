from urllib.parse import parse_qs

from fastapi import APIRouter, Request
from fastapi.responses import Response

from app.ai.buyer_conversation_agent import handle_buyer_conversation
from app.ai.conversation_agent import generate_conversation_reply
from app.ai.lead_analyzer import analyze_lead
from app.ai.buyer_intent import detect_buyer_intent
from app.models.buyer_preference import BuyerPreference
from app.services.conversation_service import (
    find_lead_by_phone,
    get_conversation_history,
    save_message,
)
from app.services.lead_query_service import save_lead_ai_analysis
from app.services.lead_service import update_lead
from app.services.whatsapp_service import send_whatsapp_message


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
    8. Send the AI reply through Twilio.
    9. Save the AI reply.
    """

    # Get incoming data from Twilio.
    raw_body = await request.body()
    form_data = parse_qs(raw_body.decode("utf-8"))

    sender = form_data.get("From", [""])[0]
    incoming_message = form_data.get("Body", [""])[0]
    message_sid = form_data.get("MessageSid", [""])[0]

    # Safe logging: mask phone number and never log full customer message.
    masked_sender = sender[-4:] if sender else "unknown"
    print("\nIncoming WhatsApp message")
    print("Sender (last 4):", masked_sender)
    print("Message SID:", message_sid)
    print("Message length:", len(incoming_message))

    # Find the lead associated with this WhatsApp number.
    lead = find_lead_by_phone(sender)

    if lead:
        lead_id = lead["lead_id"]

        # Load existing buyer preference profile BEFORE intent detection.
        # This preserves active buyer conversations across messages.
        stored_profile = lead.get("buyer_preference")
        existing_buyer_profile = None
        existing_qualification_status = None
        if stored_profile:
            try:
                existing_buyer_profile = BuyerPreference.model_validate(
                    stored_profile
                )
                existing_qualification_status = (
                    existing_buyer_profile.qualification_status
                )
            except Exception:
                existing_buyer_profile = None

        # Detect buyer intent for new conversations.
        is_buyer, _confidence = detect_buyer_intent(incoming_message)

        # If an active buyer session already exists, keep the conversation
        # in buyer mode regardless of whether the current message contains
        # buying keywords (e.g., location-only replies like "Bellandur").
        is_active_buyer_session = (
            existing_buyer_profile is not None
            and existing_qualification_status == "in_progress"
        )
        if is_active_buyer_session:
            is_buyer = True

        print(
            f"Buyer routing: is_buyer={is_buyer}, "
            f"active_session={is_active_buyer_session}, "
            f"existing_profile={existing_buyer_profile is not None}"
        )

        if is_buyer:
            # BUYER CONVERSATION FLOW
            try:
                # Save customer's incoming message.
                save_message(
                    lead_id=lead_id,
                    phone=sender,
                    sender="customer",
                    message=incoming_message,
                )

                # Get conversation history.
                conversation_history = get_conversation_history(lead_id)

                print(
                    f"Conversation history loaded: "
                    f"{len(conversation_history)} messages"
                )

                # Use the already-loaded buyer preference profile.
                current_profile = existing_buyer_profile

                # Handle the buyer conversation.
                # force_buyer_mode=True skips intent re-check inside the agent
                # so follow-up messages (location-only, etc.) are processed.
                reply_text, updated_profile, human_handoff = (
                    handle_buyer_conversation(
                        incoming_message=incoming_message,
                        current_profile=current_profile,
                        conversation_history=conversation_history,
                        lead_name=lead.get("name"),
                        force_buyer_mode=is_active_buyer_session,
                    )
                )

                # Save the updated buyer preference profile back to the lead.
                update_lead(
                    lead_id=lead_id,
                    updates={
                        "buyer_preference": updated_profile.model_dump(
                            mode="json", exclude_none=True
                        ),
                        "buyer_intent": True,
                        "qualification_status": updated_profile.qualification_status,
                    },
                )

                print(
                    f"Buyer conversation processed for lead {lead_id}. "
                    f"Human handoff: {human_handoff}"
                )

            except Exception as error:
                print(
                    f"Buyer conversation AI processing failed "
                    f"for {lead_id}: {error}"
                )

                reply_text = (
                    "Thanks for your message! I'm here to help you find "
                    "a property. Could you tell me which city or area "
                    "you're looking in?"
                )

                try:
                    save_message(
                        lead_id=lead_id,
                        phone=sender,
                        sender="customer",
                        message=incoming_message,
                    )
                except Exception:
                    pass
        else:
            try:
                save_message(
                    lead_id=lead_id,
                    phone=sender,
                    sender="customer",
                    message=incoming_message,
                )

                # STEP 2: Get conversation history.
                conversation_history = get_conversation_history(
                    lead_id
                )

                print(
                    f"Conversation history loaded: "
                    f"{len(conversation_history)} messages"
                )

                # STEP 3: Analyze the lead.
                analysis = analyze_lead(
                    lead,
                    conversation_history,
                )

                analysis_data = analysis.model_dump(
                    mode="json"
                )

                # STEP 4: Save AI analysis and CRM updates.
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

                # STEP 5: Generate a natural conversational reply.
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

                # Fallback reply if AI processing fails (seller flow only).
                reply_text = (
                    "Thanks for sharing those details. "
                    "We have received your response and our team "
                    "will review it shortly."
                )

        # STEP 6: Send the AI response through Twilio.
        try:
            result = send_whatsapp_message(
                phone=sender,
                message_body=reply_text,
            )

            print(
                f"WhatsApp delivery request successful: {result}"
            )

            # Save the outgoing AI message after sending.
            save_message(
                lead_id=lead_id,
                phone=sender,
                sender="ai",
                message=reply_text,
            )

        except Exception as error:
            print(
                f"Failed to send WhatsApp reply: {error}"
            )

    else:
        print(
            f"No lead found for WhatsApp number: {sender}"
        )

        reply_text = (
            "Hello! We could not find your lead information. "
            "Please submit the property form first."
        )

    # Return an empty TwiML response because the reply
    # was sent explicitly using the Twilio API.
    return Response(
        content=(
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response></Response>"
        ),
        media_type="application/xml",
    )