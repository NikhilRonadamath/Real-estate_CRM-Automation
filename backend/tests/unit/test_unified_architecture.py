"""Comprehensive tests for the unified NVIDIA architecture.

No real WhatsApp messages are sent. All external APIs are mocked.
"""

import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, "C:/Users/nikhil.ronadamath/OneDrive - Accenture/Desktop/Real-estate_CRM Automation/backend")

from app.ai.buyer_intent import detect_buyer_intent
from app.ai.conversation_orchestrator import (
    route_message,
    _should_force_intent,
    _is_explicit_seller_intent,
    _is_explicit_buyer_intent,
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
# Test 1: Buyer intent detection
# =====================================================================
print("\n=== Test 1: Buyer Intent Detection ===")

is_buyer, conf = detect_buyer_intent("Hi, I'm looking to buy a property. Can you help me find one?")
check(is_buyer is True, f"Buying message detected: is_buyer={is_buyer}")
check(conf > 0, f"Confidence > 0: {conf:.2f}")

is_buyer, conf = detect_buyer_intent("Bangalore Bellandur area")
check(is_buyer is False, f"Location-only not buyer: is_buyer={is_buyer}")
check(conf < 0.5, f"Confidence < 0.5: {conf:.2f}")

is_buyer, _ = detect_buyer_intent("Hello, how are you?")
check(is_buyer is False, f"Greeting not buyer: is_buyer={is_buyer}")


# =====================================================================
# Test 2: Keyword fallback extraction
# =====================================================================
print("\n=== Test 2: Keyword Fallback Extraction ===")

from app.ai.buyer_conversation_agent import _extract_preferences_keyword_fallback

result = _extract_preferences_keyword_fallback("Bangalore Bellandur area")
check("preferred_location" in result, f"Location extracted: {result}")
check("Bangalore" in result.get("preferred_location", ""), "Bangalore in location")
check("Bellandur" in result.get("preferred_location", ""), "Bellandur in location")

result = _extract_preferences_keyword_fallback("Near Whitefield")
check("preferred_location" in result, f"Whitefield location: {result}")
check("Whitefield" in result.get("preferred_location", ""), "Whitefield in location")

result = _extract_preferences_keyword_fallback("I need a 2BHK flat")
check(result.get("property_type") == "2BHK", f"Property type 2BHK: {result.get('property_type')}")

result = _extract_preferences_keyword_fallback("under 80 lakhs")
check(result.get("budget_max") == 80.0, f"Budget 80: {result.get('budget_max')}")

result = _extract_preferences_keyword_fallback("ready to move")
check(result.get("possession_preference") == "ready-to-move", f"Possession: {result.get('possession_preference')}")

result = _extract_preferences_keyword_fallback("")
check(result == {}, f"Empty message: {result}")


# =====================================================================
# Test 3: Conversation state model
# =====================================================================
print("\n=== Test 3: Conversation State Model ===")

state = ConversationState(intent="buyer")
check(state.intent == "buyer", f"Default intent: {state.intent}")
check(state.phase == "greeting", f"Default phase: {state.phase}")
check(state.status == "received", f"Default status: {state.status}")
check(state.qualification_status == "in_progress", f"Default qualification: {state.qualification_status}")
check(state.human_handoff_requested is False, f"Default handoff: {state.human_handoff_requested}")
check(state.is_active_buyer_session() is True, "Active buyer session detected")

state2 = ConversationState(intent="seller", qualification_status="in_progress")
check(state2.is_active_seller_session() is True, "Active seller session detected")

state3 = ConversationState(intent="buyer", qualification_status="human_handoff")
check(state3.is_active_buyer_session() is False, "Human handoff buyer not active")

# Test model_copy_for_storage
storage = state.model_copy_for_storage()
check("intent" in storage, "Storage has intent")
check(storage.get("updated_at") is None, "No None updated_at in storage")


# =====================================================================
# Test 4: Intent routing logic
# =====================================================================
print("\n=== Test 4: Intent Routing Logic ===")

# New conversation - buying message should route to buyer
intent = _should_force_intent(None, "I want to buy a flat in Bangalore")
check(intent == "buyer", f"New buying message routes to buyer: {intent}")

# New conversation - selling message should route to seller
intent = _should_force_intent(None, "I want to sell my property")
check(intent == "seller", f"New selling message routes to seller: {intent}")

# New conversation - greeting defaults to seller
intent = _should_force_intent(None, "Hello")
check(intent == "seller", f"Greeting defaults to seller: {intent}")

# Active buyer session - location-only message stays in buyer mode
state = ConversationState(intent="buyer", qualification_status="in_progress")
intent = _should_force_intent(state, "Bellandur")
check(intent == "buyer", f"Active buyer session keeps buyer mode: {intent}")

# Active seller session - buyer keyword switches to seller
state = ConversationState(intent="seller", qualification_status="in_progress")
intent = _should_force_intent(state, "I want to buy a house")
check(intent == "buyer", f"Explicit buyer keyword switches intent: {intent}")


# =====================================================================
# Test 5: Explicit intent switching detection
# =====================================================================
print("\n=== Test 5: Explicit Intent Switching ===")

check(_is_explicit_seller_intent("I want to sell my house"), "Seller intent detected")
check(_is_explicit_seller_intent("property valuation"), "Valuation = seller intent")
check(_is_explicit_seller_intent("Hello"), "Greeting not seller intent")

check(_is_explicit_buyer_intent("I want to buy a flat"), "Buyer intent detected")
check(_is_explicit_buyer_intent("looking for 2BHK"), "Looking for = buyer intent")
check(_is_explicit_buyer_intent("Hello"), "Greeting not buyer intent")


# =====================================================================
# Test 6: BuyerPreference model
# =====================================================================
print("\n=== Test 6: Buyer Preference Model ===")

profile = BuyerPreference()
check(profile.intent == "buy", f"Default intent: {profile.intent}")
check(profile.qualification_status == "in_progress", f"Default status: {profile.qualification_status}")
check(profile.is_complete() is False, "Incomplete profile not complete")
check(len(profile.missing_fields()) == 6, f"All 6 fields missing: {len(profile.missing_fields())}")

profile2 = BuyerPreference(
    preferred_location="Bangalore",
    property_type="flat",
    bedrooms="2BHK",
    budget_max=80.0,
    possession_preference="ready-to-move",
    purchase_timeline="3-6 months",
)
check(profile2.is_complete() is True, "Complete profile is complete")
check(len(profile2.missing_fields()) == 0, "No missing fields")

# Test model_copy for updates
profile3 = profile2.model_copy(update={"budget_max": 100.0})
check(profile3.budget_max == 100.0, f"Updated budget: {profile3.budget_max}")
check(profile2.budget_max == 80.0, "Original unchanged")


# =====================================================================
# Test 7: Orchestrator routing (mocked NVIDIA)
# =====================================================================
print("\n=== Test 7: Orchestrator Routing (Mocked NVIDIA) ===")

with patch(
    "app.ai.conversation_orchestrator.generate_nvidia_text_response"
) as mock_nvidia:
    mock_nvidia.return_value = (
        "Thanks for your message! Could you tell me your location?"
    )

    result = route_message(
        incoming_message="I want to buy a property",
        current_state=None,
        lead={
            "lead_id": "LEAD_TEST1",
            "name": "John",
            "phone": "+1234567890",
            "property_type": "",
            "location": "",
            "estimated_value": None,
            "selling_timeline": "",
            "motivation": "",
            "seller_intent": "unknown",
            "status": "new",
        },
        conversation_history=[],
        current_profile=None,
        lead_name="John",
    )

    check(result["intent"] == "buyer", f"Intent: {result['intent']}")
    check(result["processing_status"] == "completed", f"Status: {result['processing_status']}")
    check(result["human_handoff"] is False, f"Handoff: {result['human_handoff']}")
    check(
        "location" in result["reply_text"].lower() or "area" in result["reply_text"].lower(),
        "Asks for location"
    )
    check(result["updated_profile"].qualification_status == "in_progress", "Profile status in_progress")
    check(result["updated_state"].status == "completed", "State status completed")


# =====================================================================
# Test 8: Active buyer session (follow-up)
# =====================================================================
print("\n=== Test 8: Active Buyer Session Follow-up ===")

with patch(
    "app.ai.conversation_orchestrator.generate_nvidia_text_response"
) as mock_nvidia:
    mock_nvidia.return_value = (
        "Great! Bangalore is noted. What type of property?"
    )

    existing_state = ConversationState(
        intent="buyer",
        phase="collecting_preferences",
        qualification_status="in_progress",
        collected_preferences={"preferred_location": "Bangalore"},
    )

    existing_profile = BuyerPreference(
        intent="buy",
        preferred_location="Bangalore",
        qualification_status="in_progress",
    )

    result = route_message(
        incoming_message="Bellandur area",
        current_state=existing_state,
        lead={
            "lead_id": "LEAD_TEST2",
            "name": "John",
        },
        conversation_history=[
            {"sender": "ai", "message": "Which city?"},
            {"sender": "customer", "message": "Bangalore"},
        ],
        current_profile=existing_profile,
        lead_name="John",
    )

    check(result["intent"] == "buyer", f"Follow-up stays in buyer: {result['intent']}")
    check(
        result["updated_profile"].preferred_location is not None,
        "Location extracted from follow-up"
    )
    check(
        "Bangalore" in result["updated_profile"].preferred_location or
        "Bellandur" in result["updated_profile"].preferred_location,
        f"Location contains Bangalore/Bellandur: {result['updated_profile'].preferred_location}"
    )
    check(result["human_handoff"] is False, "No handoff")


# =====================================================================
# Test 9: Human handoff detection
# =====================================================================
print("\n=== Test 9: Human Handoff ===")

with patch(
    "app.ai.conversation_orchestrator.generate_nvidia_text_response"
) as mock_nvidia:
    mock_nvidia.return_value = "I'll connect you with a human."

    result = route_message(
        incoming_message="I want to talk to a human agent",
        current_state=None,
        lead={
            "lead_id": "LEAD_TEST3",
            "name": "John",
        },
        conversation_history=[],
        current_profile=None,
        lead_name="John",
    )

    check(result["human_handoff"] is True, f"Handoff detected: {result['human_handoff']}")
    check(
        result["updated_profile"].qualification_status == "human_handoff",
        f"Status: {result['updated_profile'].qualification_status}"
    )
    check(result["updated_state"].human_handoff_requested is True, "State handoff flagged")


# =====================================================================
# Test 10: Seller workflow (mocked NVIDIA)
# =====================================================================
print("\n=== Test 10: Seller Workflow ===")

with patch(
    "app.ai.conversation_orchestrator.generate_nvidia_text_response"
) as mock_nvidia_text, patch(
    "app.ai.conversation_orchestrator.generate_nvidia_structured_response"
) as mock_nvidia_struct:

    mock_nvidia_text.return_value = "Thanks for your property details."
    mock_nvidia_struct.return_value = MagicMock(
        seller_intent="ready_to_sell",
        selling_urgency="high",
        lead_score=85,
        qualification_summary="Motivated seller",
        missing_information=[],
        recommended_action="schedule_valuation",
        recommendation_reason="High urgency",
        confidence=0.9,
    )

    result = route_message(
        incoming_message="I want to sell my house in Bangalore",
        current_state=None,
        lead={
            "lead_id": "LEAD_TEST4",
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

    check(result["intent"] == "seller", f"Seller intent: {result['intent']}")
    check(result["processing_status"] == "completed", f"Status: {result['processing_status']}")
    check(result["ai_analysis"] is not None, "AI analysis returned")
    if result["ai_analysis"]:
        check(result["ai_analysis"].seller_intent == "ready_to_sell", f"AI intent: {result['ai_analysis'].seller_intent}")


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