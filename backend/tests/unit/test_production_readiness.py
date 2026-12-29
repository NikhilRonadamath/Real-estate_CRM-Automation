"""Production-readiness regression tests for unified NVIDIA architecture.

All external APIs (NVIDIA, Firebase, Twilio) are mocked.
No real WhatsApp messages are sent.
"""

import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, "C:/Users/nikhil.ronadamath/OneDrive - Accenture/Desktop/Real-estate_CRM Automation/backend")

from app.ai.buyer_intent import detect_buyer_intent
from app.ai.conversation_orchestrator import (
    route_message,
    _should_force_intent,
)
from app.models.buyer_preference import BuyerPreference
from app.models.conversation_state import ConversationState

passed = 0
failed = 0

def check(condition, msg):
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS: {msg}")
    else:
        failed += 1
        print(f"  FAIL: {msg}")


# =====================================================================
# Test 1: Unknown intent — greeting only, no NVIDIA
# =====================================================================
print("\n=== Test 1: Unknown Intent ===")

intent = _should_force_intent(None, "Hello")
check(intent == "unknown", f"Greeting routes to unknown: {intent}")

intent = _should_force_intent(None, "Hi there")
check(intent == "unknown", f"Hi routes to unknown: {intent}")

is_buyer, _ = detect_buyer_intent("Hello")
check(is_buyer is False, f"Greeting not buyer: {is_buyer}")


# =====================================================================
# Test 2: Buyer conversation memory
# =====================================================================
print("\n=== Test 2: Buyer Conversation Memory ===")

with patch(
    "app.ai.conversation_orchestrator.generate_nvidia_text_response"
) as mock_nvidia:
    mock_nvidia.return_value = (
        "Great! Bangalore is noted. What type of property?"
    )

    state1 = ConversationState(intent="buyer")
    profile1 = BuyerPreference()
    result1 = route_message(
        incoming_message="Bangalore",
        current_state=state1,
        lead={"lead_id": "LEAD_B1", "name": "John"},
        conversation_history=[],
        current_profile=profile1,
        lead_name="John",
    )
    check(result1["updated_profile"].preferred_location is not None,
          "Turn 1: location extracted")
    check(result1["updated_state"].collected_preferences.get(
        "preferred_location") is not None,
          "Turn 1: location persisted in state")

    mock_nvidia.return_value = "Got it, apartment. What is your budget?"
    state2 = result1["updated_state"]
    profile2 = result1["updated_profile"]
    result2 = route_message(
        incoming_message="apartment",
        current_state=state2,
        lead={"lead_id": "LEAD_B1", "name": "John"},
        conversation_history=[
            {"sender": "ai", "message": "What city?"},
            {"sender": "customer", "message": "Bangalore"},
        ],
        current_profile=profile2,
        lead_name="John",
    )
    check(result2["updated_profile"].property_type is not None,
          "Turn 2: property_type extracted")
    check("Bangalore" in str(result2["updated_profile"].preferred_location),
          "Turn 2: location preserved from turn 1")


# =====================================================================
# Test 3: Seller conversation memory (no repeated questions)
# =====================================================================
print("\n=== Test 3: Seller Conversation Memory ===")

with patch(
    "app.ai.conversation_orchestrator.generate_nvidia_text_response"
) as mock_nvidia_text, patch(
    "app.ai.conversation_orchestrator.generate_nvidia_structured_response"
) as mock_nvidia_struct:

    mock_nvidia_text.return_value = "Thanks for your details."
    mock_nvidia_struct.return_value = MagicMock(
        seller_intent="ready_to_sell",
        selling_urgency="high",
        lead_score=85,
        qualification_summary="Motivated",
        missing_information=[],
        recommended_action="schedule_valuation",
        recommendation_reason="High urgency",
        confidence=0.9,
    )

    result1 = route_message(
        incoming_message="I want to sell my house in Bangalore",
        current_state=None,
        lead={
            "lead_id": "LEAD_S1",
            "name": "Seller",
            "property_type": "independent house",
            "location": "Bangalore",
            "estimated_value": 10000000,
            "selling_timeline": "immediately",
            "motivation": "Relocation",
            "seller_intent": "unknown",
            "status": "new",
        },
        conversation_history=[],
        current_profile=None,
        lead_name="Seller",
    )
    check(result1["intent"] == "seller", "Seller intent detected")
    check("Bangalore" in str(result1["updated_state"].confirmed_preferences),
          "Location confirmed in turn 1")

    mock_nvidia_text.return_value = "Got it, timeline noted."
    result2 = route_message(
        incoming_message="I want to sell within 3 months",
        current_state=result1["updated_state"],
        lead={
            "lead_id": "LEAD_S1",
            "name": "Seller",
            "property_type": "independent house",
            "location": "Bangalore",
            "estimated_value": 10000000,
            "selling_timeline": "immediately",
            "motivation": "Relocation",
            "seller_intent": "unknown",
            "status": "new",
        },
        conversation_history=[
            {"sender": "ai", "message": "Where is your property?"},
            {"sender": "customer", "message": "Bangalore"},
        ],
        current_profile=None,
        lead_name="Seller",
    )
    check(result2["updated_state"].confirmed_preferences.get(
        "location") == "Bangalore",
          "Turn 2: location preserved in confirmed_preferences")
    check("location" in str(result2["updated_state"].answered_questions),
          "Turn 2: location marked as answered")


# =====================================================================
# Test 4: NVIDIA API failure — preferences preserved, not marked failed
# =====================================================================
print("\n=== Test 4: NVIDIA API Failure Handling ===")

with patch(
    "app.ai.conversation_orchestrator.generate_nvidia_text_response"
) as mock_nvidia:
    mock_nvidia.side_effect = RuntimeError("NVIDIA API unavailable")

    result = route_message(
        incoming_message="I want to buy in Bangalore",
        current_state=None,
        lead={"lead_id": "LEAD_N1", "name": "John"},
        conversation_history=[],
        current_profile=None,
        lead_name="John",
    )
    check(result["updated_profile"].preferred_location is not None,
          "NVIDIA failure: preferences still extracted via keyword fallback")
    check(result["processing_status"] == "completed",
          "NVIDIA failure: processing_status is completed (not failed)")
    check("find a property" in result["reply_text"],
          "NVIDIA failure: safe fallback reply returned")


# =====================================================================
# Test 5: Preference persistence in Firebase state
# =====================================================================
print("\n=== Test 5: Preference Persistence ===")

with patch(
    "app.ai.conversation_orchestrator.generate_nvidia_text_response"
) as mock_nvidia:
    mock_nvidia.return_value = "Great! Noted your location."

    result = route_message(
        incoming_message="Bangalore Bellandur area",
        current_state=ConversationState(
            intent="buyer",
            qualification_status="in_progress",
        ),
        lead={"lead_id": "LEAD_P1", "name": "John"},
        conversation_history=[],
        current_profile=BuyerPreference(),
        lead_name="John",
    )
    check("Bangalore" in str(result["updated_profile"].preferred_location),
          "Location extracted via keyword fallback")
    check(result["updated_state"].collected_preferences.get(
        "preferred_location") is not None,
          "Preference persisted in conversation state")
    check(result["updated_state"].phase == "collecting_preferences",
          "Phase set to collecting_preferences")


# =====================================================================
# Test 6: Twilio duplicate webhooks (idempotency)
# =====================================================================
print("\n=== Test 6: Twilio Duplicate Webhooks ===")

from app.services.idempotency_service import (
    check_and_claim_message_sid,
    STATE_COMPLETED,
)

result1 = check_and_claim_message_sid("SM_TEST_DUPLICATE_001")
check(result1 is None, "First call: MessageSid claimed (returns None)")

result2 = check_and_claim_message_sid("SM_TEST_DUPLICATE_001")
check(result2 == STATE_COMPLETED,
      "Second call: duplicate detected (returns existing status)")


# =====================================================================
# Test 7: Twilio request timeout
# =====================================================================
print("\n=== Test 7: Twilio Request Timeout ===")

from app.services.idempotency_service import (
    record_outbound_message,
    get_outbound_delivery_status,
)

record_outbound_message(
    inbound_message_sid="SM_TEST_TIMEOUT_001",
    outbound_message_sid=None,
    delivery_status="timeout",
    error_message="Request timed out",
)

status = get_outbound_delivery_status("SM_TEST_TIMEOUT_001")
check(status is not None, "Timeout: delivery status recorded")
check(status.get("outbound_delivery_status") == "timeout",
      f"Timeout: status is 'timeout' (got {status.get('outbound_delivery_status')})")


# =====================================================================
# Test 8: Failed outbound delivery — no blind resend
# =====================================================================
print("\n=== Test 8: Failed Outbound Delivery ===")

record_outbound_message(
    inbound_message_sid="SM_TEST_FAILED_001",
    outbound_message_sid=None,
    delivery_status="failed",
    error_message="Authentication error",
)

status = get_outbound_delivery_status("SM_TEST_FAILED_001")
check(status is not None, "Failed: delivery status recorded")
check(status.get("outbound_delivery_status") == "failed",
      f"Failed: status is 'failed' (got {status.get('outbound_delivery_status')})")
check("Authentication" in str(status.get("outbound_error")),
      "Failed: error message preserved")


# =====================================================================
# Test 9: Explicit intent switching
# =====================================================================
print("\n=== Test 9: Explicit Intent Switching ===")

state = ConversationState(
    intent="buyer",
    qualification_status="in_progress",
)
intent = _should_force_intent(state, "Actually, I want to sell my property")
check(intent == "seller", f"Buyer to seller switch: {intent}")

state = ConversationState(
    intent="seller",
    qualification_status="in_progress",
)
intent = _should_force_intent(state, "I want to buy a flat instead")
check(intent == "buyer", f"Seller to buyer switch: {intent}")


# =====================================================================
# Summary
# =====================================================================
print(f"\n{'='*50}")
print(f"Results: {passed} passed, {failed} failed out of {passed + failed}")
if failed == 0:
    print("ALL TESTS PASSED!")
else:
    print("SOME TESTS FAILED!")
    sys.exit(1)