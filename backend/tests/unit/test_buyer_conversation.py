"""Unit tests for the NVIDIA-powered buyer conversation agent.

Reproduces the exact bug conversation from the issue.
All external APIs (NVIDIA, Twilio, Firebase) are mocked.
"""

import json
from unittest.mock import MagicMock, patch

import pytest

from app.ai.buyer_conversation_agent import (
    handle_buyer_conversation,
    _extract_preferences_keyword_fallback,
)
from app.ai.buyer_intent import detect_buyer_intent
from app.models.buyer_preference import BuyerPreference


@pytest.fixture
def mock_nvidia_response():
    with patch(
        "app.ai.buyer_conversation_agent.generate_nvidia_text_response"
    ) as mock:
        yield mock


@pytest.fixture
def mock_twilio_send():
    with patch(
        "app.services.whatsapp_service.send_whatsapp_message"
    ) as mock:
        mock.return_value = {"status": "sent"}
        yield mock


@pytest.fixture
def mock_firestore_request():
    with patch("app.integrations.firebase.firestore_request") as mock:
        mock_response = MagicMock()
        mock_response.json.return_value = {"documents": []}
        mock.return_value = mock_response
        yield mock


@pytest.fixture
def mock_lead_update():
    with patch("app.services.lead_service.update_lead") as mock:
        mock.return_value = {"lead_id": "LEAD_TEST123"}
        yield mock


@pytest.fixture
def empty_profile():
    return BuyerPreference()


@pytest.fixture
def location_profile():
    return BuyerPreference(
        intent="buy",
        preferred_location="Bellandur, Bangalore",
        qualification_status="in_progress",
    )


class TestBuyerIntentDetection:
    def test_buying_message_detected(self):
        is_buyer, confidence = detect_buyer_intent(
            "Hi, I'm looking to buy a property. Can you help me find one?"
        )
        assert is_buyer is True
        assert confidence > 0

    def test_location_only_not_detected_as_new_buyer(self):
        is_buyer, confidence = detect_buyer_intent("Bangalore Bellandur area")
        assert is_buyer is False
        assert confidence < 0.5

    def test_location_only_with_area_keyword_scores_low(self):
        is_buyer, _ = detect_buyer_intent("Bellandur area")
        assert is_buyer is False

    def test_non_buyer_message(self):
        is_buyer, _ = detect_buyer_intent("Hello, how are you?")
        assert is_buyer is False

    def test_empty_message(self):
        is_buyer, _ = detect_buyer_intent("")
        assert is_buyer is False


class TestKeywordFallbackExtraction:
    def test_location_only_bangalore_bellandur(self):
        result = _extract_preferences_keyword_fallback(
            "Bangalore Bellandur area"
        )
        assert "preferred_location" in result
        assert "Bangalore" in result["preferred_location"]
        assert "Bellandur" in result["preferred_location"]

    def test_location_only_bellandur(self):
        result = _extract_preferences_keyword_fallback("Bellandur")
        assert "preferred_location" in result
        assert "Bellandur" in result["preferred_location"]

    def test_near_whitefield(self):
        result = _extract_preferences_keyword_fallback("Near Whitefield")
        assert "preferred_location" in result
        assert "Whitefield" in result["preferred_location"]

    def test_sarjapur_road(self):
        result = _extract_preferences_keyword_fallback("Sarjapur Road")
        assert "preferred_location" in result
        assert "Sarjapur" in result["preferred_location"]

    def test_property_type_2bhk(self):
        result = _extract_preferences_keyword_fallback("I need a 2BHK flat")
        assert result.get("property_type") == "2BHK"

    def test_budget_80_lakhs(self):
        result = _extract_preferences_keyword_fallback("under 80 lakhs")
        assert result.get("budget_max") == 80.0

    def test_ready_to_move(self):
        result = _extract_preferences_keyword_fallback(
            "ready to move 2BHK in Whitefield"
        )
        assert result.get("possession_preference") == "ready-to-move"

    def test_empty_message_returns_empty(self):
        result = _extract_preferences_keyword_fallback("")
        assert result == {}


class TestBuyerConversationHandler:
    def test_first_message_creates_profile_and_asks_location(
        self, mock_nvidia_response, mock_twilio_send,
        mock_firestore_request, mock_lead_update, empty_profile,
    ):
        mock_nvidia_response.return_value = (
            "Thanks for your message! I'm here to help you find a "
            "property. Could you tell me which city or area you're "
            "looking in?"
        )

        reply, profile, handoff = handle_buyer_conversation(
            incoming_message="Hi, I'm looking to buy a property. "
            "Can you help me find one?",
            current_profile=empty_profile,
            conversation_history=[],
            lead_name="John",
            force_buyer_mode=False,
        )

        assert handoff is False
        assert isinstance(profile, BuyerPreference)
        assert profile.qualification_status == "in_progress"
        assert "location" in reply.lower() or "area" in reply.lower()

    def test_second_message_location_extracted_via_fallback(
        self, mock_nvidia_response, mock_twilio_send,
        mock_firestore_request, mock_lead_update, location_profile,
    ):
        mock_nvidia_response.return_value = (
            "Great! Bellandur, Bangalore is noted. "
            "Are you looking for a flat, villa, or independent house?"
        )

        reply, profile, handoff = handle_buyer_conversation(
            incoming_message="Bangalore Bellandur area",
            current_profile=location_profile,
            conversation_history=[
                {"sender": "ai", "message": "Which city or area?"},
                {"sender": "customer", "message": "Bangalore Bellandur area"},
            ],
            lead_name="John",
            force_buyer_mode=True,
        )

        assert handoff is False
        assert profile.preferred_location is not None
        assert "Bangalore" in profile.preferred_location
        assert "Bellandur" in profile.preferred_location
        assert (
            "property type" in reply.lower()
            or "flat" in reply.lower()
            or "villa" in reply.lower()
        )

    def test_multi_turn_location_then_property_type(
        self, mock_nvidia_response, mock_twilio_send,
        mock_firestore_request, mock_lead_update,
    ):
        mock_nvidia_response.return_value = (
            "Great! Bangalore is noted. What type of property?"
        )
        profile = BuyerPreference()
        reply1, profile1, _ = handle_buyer_conversation(
            incoming_message="Bangalore",
            current_profile=profile,
            conversation_history=[],
            force_buyer_mode=True,
        )
        assert profile1.preferred_location is not None

        mock_nvidia_response.return_value = (
            "Got it, apartment. What is your budget?"
        )
        reply2, profile2, _ = handle_buyer_conversation(
            incoming_message="apartment",
            current_profile=profile1,
            conversation_history=[
                {"sender": "ai", "message": "What type of property?"},
                {"sender": "customer", "message": "apartment"},
            ],
            force_buyer_mode=True,
        )
        assert profile2.property_type is not None

    def test_multi_turn_full_flow(
        self, mock_nvidia_response, mock_twilio_send,
        mock_firestore_request, mock_lead_update,
    ):
        profile = BuyerPreference()
        responses = [
            "Great! Bangalore is noted. What type of property?",
            "Got it, villa. What is your budget?",
            "Under 2 crores. When do you plan to purchase?",
            "Ready-to-move preferred. All details collected.",
        ]

        for i, (msg, expected_resp) in enumerate([
            ("Bangalore", responses[0]),
            ("villa", responses[1]),
            ("under 2 crores", responses[2]),
            ("ready to move", responses[3]),
        ]):
            mock_nvidia_response.return_value = expected_resp
            reply, profile, _ = handle_buyer_conversation(
                incoming_message=msg,
                current_profile=profile,
                conversation_history=[],
                force_buyer_mode=True,
            )
            assert reply == expected_resp

        assert profile.preferred_location is not None
        assert profile.property_type is not None
        assert profile.budget_max is not None
        assert profile.possession_preference is not None

    def test_human_handoff_requested(
        self, mock_nvidia_response, mock_twilio_send,
        mock_firestore_request, mock_lead_update, empty_profile,
    ):
        mock_nvidia_response.return_value = (
            "I understand. A human sales representative will contact you."
        )

        reply, profile, handoff = handle_buyer_conversation(
            incoming_message="I want to talk to a human agent",
            current_profile=empty_profile,
            conversation_history=[],
            force_buyer_mode=True,
        )

        assert handoff is True
        assert profile.qualification_status == "human_handoff"

    def test_force_buyer_mode_skips_intent_recheck(
        self, mock_nvidia_response, mock_twilio_send,
        mock_firestore_request, mock_lead_update, empty_profile,
    ):
        mock_nvidia_response.return_value = (
            "Thanks! Could you tell me your location?"
        )

        is_buyer, _ = detect_buyer_intent("Bellandur")
        assert is_buyer is False

        reply, profile, _ = handle_buyer_conversation(
            incoming_message="Bellandur",
            current_profile=empty_profile,
            conversation_history=[],
            force_buyer_mode=True,
        )

        assert profile.preferred_location is not None
        assert "Bellandur" in profile.preferred_location

    def test_nvidia_failure_uses_fallback(
        self, mock_nvidia_response, mock_twilio_send,
        mock_firestore_request, mock_lead_update, empty_profile,
    ):
        mock_nvidia_response.side_effect = RuntimeError("API unavailable")

        reply, profile, _ = handle_buyer_conversation(
            incoming_message="I want to buy a property",
            current_profile=empty_profile,
            conversation_history=[],
            force_buyer_mode=False,
        )

        assert "help you find a property" in reply
        assert "city or area" in reply


class TestBugReproduction:
    def test_exact_bug_conversation(
        self, mock_nvidia_response, mock_twilio_send,
        mock_firestore_request, mock_lead_update,
    ):
        profile = BuyerPreference()

        mock_nvidia_response.return_value = (
            "Thanks for your message! I'm here to help you find a "
            "property. Could you tell me which city or area you're "
            "looking in?"
        )

        reply1, profile1, _ = handle_buyer_conversation(
            incoming_message="Hi, I'm looking to buy a property. "
            "Can you help me find one?",
            current_profile=profile,
            conversation_history=[],
            lead_name="Customer",
        )

        assert "looking in" in reply1.lower() or "area" in reply1.lower()
        assert profile1.qualification_status == "in_progress"

        mock_nvidia_response.return_value = (
            "Great! Bellandur, Bangalore is noted. "
            "Are you looking for a flat, villa, or "
            "independent house?"
        )

        reply2, profile2, _ = handle_buyer_conversation(
            incoming_message="Bangalore Bellandur area",
            current_profile=profile1,
            conversation_history=[
                {"sender": "ai", "message": reply1},
                {"sender": "customer", "message": "Bangalore Bellandur area"},
            ],
            lead_name="Customer",
            force_buyer_mode=True,
        )

        assert profile2.preferred_location is not None
        assert "Bangalore" in profile2.preferred_location
        assert "Bellandur" in profile2.preferred_location

        assert (
            "flat" in reply2.lower()
            or "villa" in reply2.lower()
            or "house" in reply2.lower()
        )
        assert "which city" not in reply2.lower()
        assert "which area" not in reply2.lower()
        assert "looking in" not in reply2.lower()