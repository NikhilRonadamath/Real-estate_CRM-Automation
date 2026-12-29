"""Shared test fixtures and configuration."""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from faker import Faker

# Add backend to path for imports
BACKEND_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BACKEND_DIR))

fake = Faker()


@pytest.fixture
def fake_data():
    """Provide a Faker instance for test data generation."""
    return fake


@pytest.fixture
def mock_firestore():
    """Mock Firestore client for unit tests."""
    with patch("app.integrations.firebase.firestore_request") as mock:
        yield mock


@pytest.fixture
def mock_twilio():
    """Mock Twilio client for unit tests."""
    with patch("app.services.whatsapp_service.get_twilio_client") as mock:
        client = MagicMock()
        client.messages.create = MagicMock(
            return_value=MagicMock(sid="SM123", status="sent")
        )
        mock.return_value = client
        yield mock


@pytest.fixture
def mock_groq():
    """Mock Groq client for unit tests."""
    with patch("app.ai.llm_client.Groq") as mock:
        client = MagicMock()
        # Mock structured response
        client.chat.completions.create = MagicMock(
            return_value=MagicMock(
                choices=[
                    MagicMock(
                        message=MagicMock(
                            content='{"seller_intent": "ready_to_sell", "motivation_analysis": "Test", "selling_urgency": "high", "lead_score": 80, "qualification_summary": "Test", "missing_information": [], "recommended_action": "schedule_valuation", "recommendation_reason": "Test", "confidence": 0.9}'
                        )
                    )
                ]
            )
        )
        mock.return_value = client
        yield mock


@pytest.fixture
def sample_lead():
    """Provide a sample lead dictionary for testing."""
    return {
        "lead_id": "LEAD_ABC123",
        "name": "John Doe",
        "email": "john@example.com",
        "phone": "+15551234567",
        "property_type": "residential",
        "location": "New York, NY",
        "estimated_value": 500000.0,
        "selling_timeline": "within_3_months",
        "motivation": "Relocating for work",
        "status": "new",
        "source": "website_form",
        "seller_intent": "unknown",
        "lead_score": 0,
        "ai_enabled": False,
        "preferred_channel": "whatsapp",
        "whatsapp_opt_in": True,
        "consent_source": "form",
        "consent_recorded_at": "2024-01-15T10:00:00Z",
        "do_not_contact": False,
        "recovery_attempts": 0,
        "retry_count": 0,
        "recovery_status": "not_started",
        "last_contacted_at": None,
        "next_contact_at": None,
        "ai_status": "ready",
        "created_at": "2024-01-15T10:00:00Z",
        "updated_at": "2024-01-15T10:00:00Z",
    }


@pytest.fixture
def sample_lead_create():
    """Provide a sample LeadCreate model for testing."""
    from app.models.lead import LeadCreate

    return LeadCreate(
        name="Jane Smith",
        email="jane@example.com",
        phone="+15559876543",
        property_type="commercial",
        location="Los Angeles, CA",
        estimated_value=750000.0,
        selling_timeline="within_6_months",
        motivation="Investment property sale",
        preferred_channel="whatsapp",
        sms_opt_in=False,
        email_opt_in=True,
        whatsapp_opt_in=True,
        outreach_consent=True,
        do_not_contact=False,
    )