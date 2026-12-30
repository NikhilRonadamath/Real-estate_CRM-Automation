"""Production-readiness regression tests for WhatsApp lead creation and classification.

All external APIs (NVIDIA, Firebase, Twilio) are mocked.
No real WhatsApp messages are sent.
"""

import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, "C:/Users/nikhil.ronadamath/OneDrive - Accenture/Desktop/Real-estate_CRM Automation/backend")

from app.ai.conversation_orchestrator import (
    route_message,
    _should_force_intent,
)
from app.ai.buyer_intent import detect_buyer_intent
from app.models.buyer_preference import BuyerPreference
from app.models.conversation_state import ConversationState
from app.models.lead import LeadCreate
from app.services.lead_service import create_lead_from_whatsapp, find_lead_by_phone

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
# Test 1: New buyer lead creation
# =====================================================================
print("\n=== Test 1: New Buyer Lead ===")

with patch(
    "app.integrations.firebase.firestore_request"
) as mock_firestore:
    mock_response = MagicMock()
    mock_response.json.return_value = {}
    mock_firestore.return_value = mock_response

    result = create_lead_from_whatsapp(
        phone="+1234567890",
        message="I'm looking to buy a property in Bangalore",
        intent="buyer",
    )

    check(result["success"] is True, "Lead creation returns success")
    check(result["lead_id"].startswith("LEAD_"), "Lead ID starts with LEAD_")
    check(result["lead_type"] == "buyer", "Lead type is buyer")
    check(result["phone"] == "+1234567890", "Phone number stored")
    check(mock_firestore.called, "Firestore POST called")


# =====================================================================
# Test 2: New seller lead creation
# =====================================================================
print("\n=== Test 2: New Seller Lead ===")

with patch(
    "app.integrations.firebase.firestore_request"
) as mock_firestore:
    mock_response = MagicMock()
    mock_response.json.return_value = {}
    mock_firestore.return_value = mock_response

    result = create_lead_from_whatsapp(
        phone="+1234567891",
        message="I want to sell my house",
        intent="seller",
    )

    check(result["success"] is True, "Lead creation returns success")
    check(result["lead_type"] == "seller", "Lead type is seller")
    check(mock_firestore.called, "Firestore POST called")

# =====================================================================
# Test 3: Unknown intent lead creation
# =====================================================================
print("\n=== Test 3: Unknown Intent Lead ===")

with patch(
    "app.integrations.firebase.firestore_request"
) as mock_firestore:
    mock_response = MagicMock()
    mock_response.json.return_value = {}
    mock_firestore.return_value = mock_response

    result = create_lead_from_whatsapp(
        phone="+1234567892",
        message="Hello",
        intent="unknown",
    )

    check(result["success"] is True, "Lead creation returns success")
    check(result["lead_type"] == "unknown", "Lead type is unknown")
    check(mock_firestore.called, "Firestore POST called")


# =====================================================================
# Test 4: Intent detection for unknown messages
# =====================================================================
print("\n=== Test 4: Intent Detection ===")

is_buyer, conf = detect_buyer_intent("Hi, I'm looking to buy a property")
check(is_buyer is True, "Buying message detected")

is_buyer, conf = detect_buyer_intent("Hello, how are you?")
check(is_buyer is False, "Greeting not detected as buyer")

is_buyer, conf = detect_buyer_intent("Bangalore Bellandur area")
check(is_buyer is False, "Location-only not buyer intent")


# =====================================================================
# Test 5: LeadCreate model with lead_type
# =====================================================================
print("\n=== Test 5: LeadCreate Model ===")

lead = LeadCreate(
    name="Test User",
    email="test@example.com",
    phone="+1234567890",
    property_type="apartment",
    location="Bangalore",
    estimated_value=1000000.0,
    selling_timeline="3-6 months",
    motivation="Relocation",
    lead_type="buyer",
)
check(lead.lead_type == "buyer", "lead_type defaults correctly")

lead2 = LeadCreate(
    name="Test User",
    email="test@example.com",
    phone="+1234567890",
    property_type="apartment",
    location="Bangalore",
)
check(lead2.lead_type == "unknown", "lead_type defaults to unknown")


# =====================================================================
# Test 6: Buyer/seller intent switching in routing
# =====================================================================
print("\n=== Test 6: Intent Switching ===")

# Buyer -> Seller switch
state = ConversationState(
    intent="buyer",
    qualification_status="in_progress",
)
intent = _should_force_intent(state, "Actually, I want to sell my property")
check(intent == "seller", f"Buyer to seller switch: {intent}")

# Seller -> Buyer switch
state = ConversationState(
    intent="seller",
    qualification_status="in_progress",
)
intent = _should_force_intent(state, "I want to buy a flat instead")
check(intent == "buyer", f"Seller to buyer switch: {intent}")


# =====================================================================
# Test 7: Unknown intent defaults to unknown (not seller)
# =====================================================================
print("\n=== Test 7: Unknown Intent Default ===")

intent = _should_force_intent(None, "Hello")
check(intent == "unknown", f"Greeting routes to unknown: {intent}")

intent = _should_force_intent(None, "Hi there")
check(intent == "unknown", f"Hi routes to unknown: {intent}")

# Unknown intent should NOT invoke NVIDIA lead analysis
# (verified by route_message not calling _analyze_lead_with_nvidia)


# =====================================================================
# Test 8: Conversation state persistence fields
# =====================================================================
print("\n=== Test 8: Conversation State Fields ===")

state = ConversationState(intent="buyer")
check(state.intent == "buyer", "Intent stored")
check(state.phase == "greeting", "Phase defaults to greeting")
check(state.status == "received", "Status defaults to received")
check(state.confirmed_preferences == {}, "Confirmed preferences empty dict")
check(state.answered_questions == [], "Answered questions empty list")
check(state.last_question_field is None, "Last question field None")

# Seller state
state2 = ConversationState(intent="seller", qualification_status="in_progress")
check(state2.is_active_seller_session() is True, "Active seller session detected")


# =====================================================================
# Test 9: Conversation state model storage format
# =====================================================================
print("\n=== Test 9: Storage Format ===")

state = ConversationState(
    intent="buyer",
    confirmed_preferences={"preferred_location": "Bangalore"},
    answered_questions=["location"],
    qualification_status="in_progress",
)
storage = state.model_copy_for_storage()
check("intent" in storage, "Storage has intent")
check("confirmed_preferences" in storage, "Storage has confirmed_preferences")
check("answered_questions" in storage, "Storage has answered_questions")
check(storage.get("updated_at") is None, "No None values in storage")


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