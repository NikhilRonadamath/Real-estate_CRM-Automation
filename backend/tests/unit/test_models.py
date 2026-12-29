"""Unit tests for Pydantic models."""
import pytest
from pydantic import ValidationError

from app.models.lead import LeadCreate, LeadResponse, LeadStatusUpdate
from app.models.ai_response import AILeadAnalysis


class TestLeadCreate:
    """Tests for LeadCreate model."""

    def test_valid_lead_create(self, sample_lead_create):
        """Test creating a valid lead."""
        assert sample_lead_create.name == "Jane Smith"
        assert sample_lead_create.email == "jane@example.com"
        assert sample_lead_create.phone == "+15559876543"
        assert sample_lead_create.property_type == "commercial"
        assert sample_lead_create.location == "Los Angeles, CA"
        assert sample_lead_create.estimated_value == 750000.0
        assert sample_lead_create.selling_timeline == "within_6_months"
        assert sample_lead_create.motivation == "Investment property sale"
        assert sample_lead_create.preferred_channel == "whatsapp"
        assert sample_lead_create.whatsapp_opt_in is True
        assert sample_lead_create.outreach_consent is True
        assert sample_lead_create.do_not_contact is False

    def test_minimal_valid_lead(self):
        """Test creating a lead with only required fields."""
        lead = LeadCreate(
            name="John Doe",
            email="john@example.com",
            phone="+15551234567",
            property_type="residential",
            location="New York, NY",
        )
        assert lead.name == "John Doe"
        assert lead.estimated_value is None
        assert lead.motivation is None
        assert lead.preferred_channel is None
        assert lead.sms_opt_in is False
        assert lead.email_opt_in is False
        assert lead.whatsapp_opt_in is False
        assert lead.outreach_consent is False
        assert lead.do_not_contact is False