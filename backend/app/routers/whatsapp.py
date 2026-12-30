from urllib.parse import parse_qs

from fastapi import APIRouter, Request
from fastapi.responses import Response

from app.ai.conversation_orchestrator import route_message
from app.ai.buyer_intent import detect_buyer_intent
from app.models.buyer_preference import BuyerPreference
from app.models.conversation_state import ConversationState
from app.ai.conversation_orchestrator import _is_explicit_seller_intent
from app.services.conversation_service import (
    find_lead_by_phone,
    get_conversation_history,
    save_message,
    save_conversation_state,
    load_conversation_state,
)
from app.services.idempotency_service import (
    check_and_claim_message_sid,
    update_message_sid_status,
    record_outbound_message,
    get_outbound_delivery_status,
    STATE_RECEIVED,
    STATE_PROCESSING,
    STATE_COMPLETED,
    STATE_FAILED,
)
from app.services.lead_service import update_lead, create_lead_from_whatsapp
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
    2. Check MessageSid idempotency (reject duplicates).
    3. Mark message as processing.
    4. Find the associated lead.
    5. Load conversation state and history from Firebase.
    6. Route through central conversation orchestrator (NVIDIA).
    7. Persist updated conversation state and preferences.
    8. Send the AI reply through Twilio.
    9. Save the AI reply.
    10. Mark message as completed/failed.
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

    # STEP 1: Idempotency check - reject duplicate webhook deliveries.
    existing_status = check_and_claim_message_sid(message_sid)
    if existing_status is not None:
        # Duplicate message already processed or being processed.
        print(
            f"Duplicate MessageSid ignored (status={existing_status})"
        )
        return Response(
            content=(
                '<?xml version="1.0" encoding="UTF-8"?>'
                "<Response></Response>"
            ),
            media_type="application/xml",
        )

    # STEP 2: Mark message as processing.
    update_message_sid_status(message_sid, STATE_PROCESSING)

    # Find the lead associated with this WhatsApp number.
    lead = find_lead_by_phone(sender)

    if lead:
        lead_id = lead["lead_id"]

        # Save customer's incoming message.
        try:
            save_message(
                lead_id=lead_id,
                phone=sender,
                sender="customer",
                message=incoming_message,
            )
        except Exception as error:
            print(f"Failed to save customer message: {error}")
            update_message_sid_status(message_sid, STATE_FAILED)
            return Response(
                content=(
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    "<Response></Response>"
                ),
                media_type="application/xml",
            )

        # Load existing conversation state from Firebase.
        stored_state = load_conversation_state(lead_id)
        current_state = None
        if stored_state:
            try:
                current_state = ConversationState.model_validate(stored_state)
            except Exception:
                current_state = None

        # Load existing buyer preference profile.
        stored_profile = lead.get("buyer_preference")
        current_profile = None
        if stored_profile:
            try:
                current_profile = BuyerPreference.model_validate(
                    stored_profile
                )
            except Exception:
                current_profile = None

        # Load conversation history.
        conversation_history = get_conversation_history(lead_id)

        print(
            f"Conversation history loaded: "
            f"{len(conversation_history)} messages"
        )
        print(
            f"Existing conversation state: "
            f"{current_state is not None}"
        )

        # Route through central orchestrator (NVIDIA).
        try:
            result = route_message(
                incoming_message=incoming_message,
                current_state=current_state,
                lead=lead,
                conversation_history=conversation_history,
                current_profile=current_profile,
                lead_name=lead.get("name"),
            )

            reply_text = result["reply_text"]
            updated_state = result["updated_state"]
            updated_profile = result["updated_profile"]
            human_handoff = result["human_handoff"]
            ai_analysis = result["ai_analysis"]
            processing_status = result["processing_status"]

            print(
                f"Orchestrator result: intent={result['intent']}, "
                f"status={processing_status}, "
                f"human_handoff={human_handoff}"
            )

            # Persist updated conversation state to Firebase.
            try:
                save_conversation_state(
                    lead_id=lead_id,
                    state=updated_state.model_dump(mode="json", exclude_none=True),
                )
            except Exception as error:
                print(f"Failed to save conversation state: {error}")

            # Persist updated buyer preference profile.
            if updated_profile is not None:
                try:
                    update_lead(
                        lead_id=lead_id,
                        updates={
                            "buyer_preference": updated_profile.model_dump(
                                mode="json", exclude_none=True
                            ),
                            "buyer_intent": result["intent"] == "buyer",
                            "qualification_status": updated_profile.qualification_status,
                        },
                    )
                except Exception as error:
                    print(f"Failed to save buyer preference: {error}")

            # Save AI lead analysis for seller conversations.
            if ai_analysis is not None:
                try:
                    from app.services.lead_query_service import save_lead_ai_analysis
                    save_lead_ai_analysis(
                        lead_id,
                        ai_analysis.model_dump(mode="json"),
                    )
                except Exception as error:
                    print(f"Failed to save AI analysis: {error}")

        except Exception as error:
            print(
                f"Orchestrator processing failed "
                f"for {lead_id}: {error}"
            )
            processing_status = STATE_FAILED
            reply_text = (
                "Thanks for sharing those details. "
                "We have received your response and our team "
                "will review it shortly."
            )

        # Send the AI response through Twilio with delivery tracking.
        # Check for existing outbound delivery to prevent duplicate sends.
        existing_outbound = get_outbound_delivery_status(message_sid)
        if existing_outbound and existing_outbound.get(
            "outbound_delivery_status"
        ) in ("accepted", "completed"):
            # Message already delivered successfully; do not resend.
            print(
                f"Outbound already delivered for {message_sid[-8:]}, "
                f"skipping resend"
            )
        else:
            delivery_status = "unknown"
            outbound_sid = None
            error_message = None

            try:
                result = send_whatsapp_message(
                    phone=sender,
                    message_body=reply_text,
                )

                # Twilio API accepted the request.
                outbound_sid = (
                    result.get("sid")
                    if isinstance(result, dict)
                    else getattr(result, "sid", None)
                )
                delivery_status = "accepted"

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

            except TimeoutError as error:
                delivery_status = "timeout"
                error_message = str(error)
                print(
                    f"WhatsApp delivery timed out: {error}"
                )
                # Do NOT blindly resend after timeout — mark for
                # manual reconciliation.

            except Exception as error:
                error_str = str(error).lower()
                # Classify common rejection patterns.
                if any(
                    kw in error_str
                    for kw in (
                        "unauthorized",
                        "authentication",
                        "invalid",
                        "forbidden",
                        "not found",
                        "quota",
                        "rate limit",
                    )
                ):
                    delivery_status = "rejected"
                else:
                    delivery_status = "failed"
                error_message = str(error)
                print(
                    f"Failed to send WhatsApp reply: {error}"
                )
                processing_status = STATE_FAILED

            # Record outbound delivery status for reconciliation.
            try:
                record_outbound_message(
                    inbound_message_sid=message_sid,
                    outbound_message_sid=outbound_sid,
                    delivery_status=delivery_status,
                    error_message=error_message,
                )
            except Exception as record_error:
                print(
                    f"Failed to record outbound delivery: {record_error}"
                )

        # Mark message as completed/failed.
        update_message_sid_status(message_sid, processing_status)

    else:
        # No existing lead found — create one from the WhatsApp message.
        print(
            f"No lead found for WhatsApp number: {sender}"
        )

        # Detect initial intent from the incoming message.
        is_buyer, _confidence = detect_buyer_intent(incoming_message)

        # Determine lead_type based on intent keywords.
        if is_buyer:
            lead_type = "buyer"
        elif _is_explicit_seller_intent(incoming_message):
            lead_type = "seller"
        else:
            lead_type = "unknown"

        print(
            f"Detected intent: {lead_type} for new WhatsApp lead"
        )
        # Create the lead from the WhatsApp message.
        try:
            created = create_lead_from_whatsapp(
                phone=sender,
                message=incoming_message,
                intent=lead_type,
            )
            lead_id = created["lead_id"]
            print(
                f"Created new lead {lead_id} from WhatsApp message"
            )
        except Exception as error:
            print(
                f"Failed to create lead from WhatsApp: {error}"
            )
            # Fallback: send apology and mark completed.
            reply_text = (
                "Hello! We're having trouble setting up your profile. "
                "Please try again later or submit the property form."
            )
            try:
                send_whatsapp_message(
                    phone=sender,
                    message_body=reply_text,
                )
            except Exception:
                pass
            update_message_sid_status(message_sid, STATE_COMPLETED)
            return Response(
                content=(
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    "<Response></Response>"
                ),
                media_type="application/xml",
            )

        # Save the incoming customer message.
        try:
            save_message(
                lead_id=lead_id,
                phone=sender,
                sender="customer",
                message=incoming_message,
            )
        except Exception as error:
            print(f"Failed to save customer message: {error}")
            update_message_sid_status(message_sid, STATE_FAILED)
            return Response(
                content=(
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    "<Response></Response>"
                ),
                media_type="application/xml",
            )

        # Initialize conversation state with the detected intent.
        current_state = ConversationState(
            intent=lead_type,
            phase="greeting",
            status="processing",
        )

        # Initialize buyer preference profile if buyer intent.
        current_profile = None
        if lead_type == "buyer":
            current_profile = BuyerPreference()

        # Load conversation history (will be empty for new lead).
        conversation_history = get_conversation_history(lead_id)

        # Build lead dict for orchestrator compatibility.
        lead = {
            "lead_id": lead_id,
            "name": "WhatsApp Customer",
            "phone": sender,
            "property_type": "",
            "location": "",
            "estimated_value": None,
            "selling_timeline": "",
            "motivation": incoming_message[:500] if incoming_message else "",
            "seller_intent": lead_type,
            "status": "new",
            "lead_type": lead_type,
            "source": "whatsapp",
        }

        # Route through central orchestrator (NVIDIA).
        try:
            result = route_message(
                incoming_message=incoming_message,
                current_state=current_state,
                lead=lead,
                conversation_history=conversation_history,
                current_profile=current_profile,
                lead_name="WhatsApp Customer",
            )

            reply_text = result["reply_text"]
            updated_state = result["updated_state"]
            updated_profile = result["updated_profile"]
            human_handoff = result["human_handoff"]
            ai_analysis = result["ai_analysis"]
            processing_status = result["processing_status"]

            print(
                f"Orchestrator result: intent={result['intent']}, "
                f"status={processing_status}, "
                f"human_handoff={human_handoff}"
            )

            # Persist updated conversation state to Firebase.
            try:
                save_conversation_state(
                    lead_id=lead_id,
                    state=updated_state.model_dump(mode="json", exclude_none=True),
                )
            except Exception as error:
                print(f"Failed to save conversation state: {error}")

            # Persist updated buyer preference profile.
            if updated_profile is not None:
                try:
                    update_lead(
                        lead_id=lead_id,
                        updates={
                            "buyer_preference": updated_profile.model_dump(
                                mode="json", exclude_none=True
                            ),
                            "lead_type": result["intent"],
                            "qualification_status": updated_profile.qualification_status,
                        },
                    )
                except Exception as error:
                    print(f"Failed to save buyer preference: {error}")

            # Save AI lead analysis for seller conversations.
            if ai_analysis is not None:
                try:
                    from app.services.lead_query_service import save_lead_ai_analysis
                    save_lead_ai_analysis(
                        lead_id,
                        ai_analysis.model_dump(mode="json"),
                    )
                except Exception as error:
                    print(f"Failed to save AI analysis: {error}")

        except Exception as error:
            print(
                f"Orchestrator processing failed "
                f"for {lead_id}: {error}"
            )
            processing_status = STATE_FAILED
            reply_text = (
                "Thanks for sharing those details. "
                "We have received your response and our team "
                "will review it shortly."
            )

        # Send the AI response through Twilio with delivery tracking.
        existing_outbound = get_outbound_delivery_status(message_sid)
        if existing_outbound and existing_outbound.get(
            "outbound_delivery_status"
        ) in ("accepted", "completed"):
            print(
                f"Outbound already delivered for {message_sid[-8:]}, "
                f"skipping resend"
            )
        else:
            delivery_status = "unknown"
            outbound_sid = None
            error_message = None

            try:
                result = send_whatsapp_message(
                    phone=sender,
                    message_body=reply_text,
                )

                outbound_sid = (
                    result.get("sid")
                    if isinstance(result, dict)
                    else getattr(result, "sid", None)
                )
                delivery_status = "accepted"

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

            except TimeoutError as error:
                delivery_status = "timeout"
                error_message = str(error)
                print(
                    f"WhatsApp delivery timed out: {error}"
                )

            except Exception as error:
                error_str = str(error).lower()
                if any(
                    kw in error_str
                    for kw in (
                        "unauthorized",
                        "authentication",
                        "invalid",
                        "forbidden",
                        "not found",
                        "quota",
                        "rate limit",
                    )
                ):
                    delivery_status = "rejected"
                else:
                    delivery_status = "failed"
                error_message = str(error)
                print(
                    f"Failed to send WhatsApp reply: {error}"
                )
                processing_status = STATE_FAILED

            try:
                record_outbound_message(
                    inbound_message_sid=message_sid,
                    outbound_message_sid=outbound_sid,
                    delivery_status=delivery_status,
                    error_message=error_message,
                )
            except Exception as record_error:
                print(
                    f"Failed to record outbound delivery: {record_error}"
                )

        # Mark message as completed/failed.
        update_message_sid_status(message_sid, processing_status)
    # Return an empty TwiML response because the reply
    # was sent explicitly using the Twilio API.
    return Response(
        content=(
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response></Response>"
        ),
        media_type="application/xml",
    )