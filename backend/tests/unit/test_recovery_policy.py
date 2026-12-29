"""Unit tests for recovery policy logic."""
import pytest
from datetime import datetime, timezone, timedelta

from app.services.recovery_policy import evaluate_lead, parse_datetime, INACTIVITY_DAYS, MAX_RECOVERY_ATTEMPTS


class TestParseDatetime:
    """Tests for parse_datetime helper function."""

    def test_parse_none(self):
        """Test parsing None returns None."""
        assert parse_datetime(None) is None

    def test_parse_datetime_object(self):
        """Test parsing datetime object returns UTC datetime."""
        dt = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        result = parse_datetime(dt)
        assert result == dt

    def test_parse_iso_string_with_z(self):
        """Test parsing ISO string with Z suffix."""
        result = parse_datetime("2024-01-15T10:00:00Z")
        expected = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        assert result == expected

    def test_parse_iso_string_with_offset(self):
        """Test parsing ISO string with timezone offset."""
        result = parse_datetime("2024-01-15T10:00:00+05:30")
        expected = datetime(2024, 1, 15, 4, 30, 0, tzinfo=timezone.utc)
        assert result == expected

    def test_parse_invalid_string(self):
        """Test parsing invalid string returns None."""
        assert parse_datetime("not-a-date") is None

    def test_parse_naive_datetime(self):
        """Test parsing naive datetime assumes UTC."""
        dt = datetime(2024, 1, 15, 10, 0, 0)
        result = parse_datetime(dt)
        expected = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        assert result == expected


class TestEvaluateLead:
    """Tests for evaluate_lead function."""

    def make_base_lead(self, overrides=None):
        """Create a base eligible lead with optional overrides."""
        base = {
            "lead_id": "LEAD_TEST123",
            "name": "Test Seller",
            "status": "new",
            "preferred_channel": "whatsapp",
            "whatsapp_opt_in": True,
            "consent_source": "form",
            "consent_recorded_at": "2024-01-15T10:00:00Z",
            "recovery_attempts": 0,
            "ai_enabled": True,
            "ai_status": "ready",
            "next_contact_at": None,
            "last_contacted_at": "2023-12-01T10:00:00Z",
            "created_at": "2023-12-01T10:00:00Z",
            "do_not_contact": False,
        }
        if overrides:
            base.update(overrides)
        return base

    def test_eligible_lead(self):
        """Test a fully eligible lead returns eligible=True."""
        lead = self.make_base_lead()
        result = evaluate_lead(lead)

        assert result["eligible"] is True
        assert result["reasons"] == []
        assert result["lead_id"] == "LEAD_TEST123"
        assert result["name"] == "Test Seller"
        assert result["channel"] == "whatsapp"

    def test_blocked_by_status(self):
        """Test lead blocked by invalid status."""
        lead = self.make_base_lead({"status": "qualified"})
        result = evaluate_lead(lead)

        assert result["eligible"] is False
        assert "Lead status is not eligible" in result["reasons"]

    def test_blocked_by_do_not_contact(self):
        """Test lead blocked by do_not_contact flag."""
        lead = self.make_base_lead({"do_not_contact": True})
        result = evaluate_lead(lead)

        assert result["eligible"] is False
        assert "Seller opted out of communication" in result["reasons"]

    def test_blocked_by_invalid_channel(self):
        """Test lead blocked by invalid channel."""
        lead = self.make_base_lead({"preferred_channel": "invalid"})
        result = evaluate_lead(lead)

        assert result["eligible"] is False
        assert "Invalid communication channel" in result["reasons"]