"""Unit tests for AI response Pydantic models."""
import pytest
from pydantic import ValidationError

from app.models.ai_response import AILeadAnalysis


class TestAILeadAnalysis:
    """Tests for AILeadAnalysis model."""

    def test_valid_analysis(self):
        """Test creating a valid AI lead analysis."""
        analysis = AILeadAnalysis(
            seller_intent="ready_to_sell",
            motivation_analysis="Seller wants to relocate quickly",
            selling_urgency="high",
            lead_score=85,
            qualification_summary="Highly qualified lead",
            missing_information=[],
            recommended_action="schedule_valuation",
            recommendation_reason="Ready to sell with high urgency",
            confidence=0.9,
        )
        assert analysis.seller_intent == "ready_to_sell"
        assert analysis.selling_urgency == "high"
        assert analysis.lead_score == 85
        assert analysis.confidence == 0.9

    def test_lead_score_bounds(self):
        """Test lead_score must be between 0 and 100."""
        with pytest.raises(ValidationError):
            AILeadAnalysis(
                seller_intent="ready_to_sell",
                motivation_analysis="Test",
                selling_urgency="high",
                lead_score=101,
                qualification_summary="Test",
                missing_information=[],
                recommended_action="schedule_valuation",
                recommendation_reason="Test",
                confidence=0.9,
            )

        with pytest.raises(ValidationError):
            AILeadAnalysis(
                seller_intent="ready_to_sell",
                motivation_analysis="Test",
                selling_urgency="high",
                lead_score=-1,
                qualification_summary="Test",
                missing_information=[],
                recommended_action="schedule_valuation",
                recommendation_reason="Test",
                confidence=0.9,
            )

    def test_confidence_bounds(self):
        """Test confidence must be between 0 and 1."""
        with pytest.raises(ValidationError):
            AILeadAnalysis(
                seller_intent="ready_to_sell",
                motivation_analysis="Test",
                selling_urgency="high",
                lead_score=50,
                qualification_summary="Test",
                missing_information=[],
                recommended_action="schedule_valuation",
                recommendation_reason="Test",
                confidence=1.5,
            )

    def test_all_seller_intent_values(self):
        """Test all valid seller_intent values."""
        valid_intents = [
            "ready_to_sell",
            "exploring",
            "not_interested",
            "uncertain",
            "unknown",
        ]
        for intent in valid_intents:
            analysis = AILeadAnalysis(
                seller_intent=intent,
                motivation_analysis="Test",
                selling_urgency="medium",
                lead_score=50,
                qualification_summary="Test",
                missing_information=[],
                recommended_action="nurture_lead",
                recommendation_reason="Test",
                confidence=0.5,
            )
            assert analysis.seller_intent == intent

    def test_all_selling_urgency_values(self):
        """Test all valid selling_urgency values."""
        valid_urgencies = [
            "immediate",
            "high",
            "medium",
            "low",
            "unknown",
        ]
        for urgency in valid_urgencies:
            analysis = AILeadAnalysis(
                seller_intent="exploring",
                motivation_analysis="Test",
                selling_urgency=urgency,
                lead_score=50,
                qualification_summary="Test",
                missing_information=[],
                recommended_action="nurture_lead",
                recommendation_reason="Test",
                confidence=0.5,
            )
            assert analysis.selling_urgency == urgency

    def test_all_recommended_actions(self):
        """Test all valid recommended_action values."""
        valid_actions = [
            "schedule_valuation",
            "contact_seller",
            "request_property_details",
            "nurture_lead",
            "human_handoff",
            "no_action",
        ]
        for action in valid_actions:
            analysis = AILeadAnalysis(
                seller_intent="exploring",
                motivation_analysis="Test",
                selling_urgency="medium",
                lead_score=50,
                qualification_summary="Test",
                missing_information=[],
                recommended_action=action,
                recommendation_reason="Test",
                confidence=0.5,
            )
            assert analysis.recommended_action == action