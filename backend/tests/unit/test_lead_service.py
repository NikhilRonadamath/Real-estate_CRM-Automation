"""Unit tests for lead service functions."""
import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock

from app.services.lead_service import (
    encode_fields,
    decode_fields,
    encode_value,
    decode_value,
    create_lead,
    get_leads,
    LeadService,
)


class TestEncodeDecode:
    """Tests for Firestore field encoding/decoding."""

    def test_encode_decode_none(self):
        """Test encoding and decoding None values."""
        encoded = encode_value(None)
        assert encoded == {"nullValue": None}
        assert decode_value(encoded) is None

    def test_encode_decode_bool(self):
        """Test encoding and decoding boolean values."""
        for val in [True, False]:
            encoded = encode_value(val)
            assert encoded == {"booleanValue": val}
            assert decode_value(encoded) == val

    def test_encode_decode_int(self):
        """Test encoding and decoding integer values."""
        for val in [0, 42, -10, 1000000]:
            encoded = encode_value(val)
            assert encoded == {"integerValue": str(val)}
            assert decode_value(encoded) == val

    def test_encode_decode_float(self):
        """Test encoding and decoding float values."""
        for val in [0.0, 3.14, -2.5, 1e6]:
            encoded = encode_value(val)
            assert encoded == {"doubleValue": val}
            assert decode_value(encoded) == val

    def test_encode_decode_string(self):
        """Test encoding and decoding string values."""
        for val in ["", "hello", "hello world", "🏠"]:
            encoded = encode_value(val)
            assert encoded == {"stringValue": val}
            assert decode_value(encoded) == val

    def test_encode_decode_dict(self):
        """Test encoding and decoding nested dictionaries."""
        val = {"nested": {"key": "value"}, "number": 42}
        encoded = encode_value(val)
        assert "mapValue" in encoded
        decoded = decode_value(encoded)
        assert decoded == val

    def test_encode_decode_list(self):
        """Test encoding and decoding lists."""
        val = [1, "two", 3.0, True, None]
        encoded = encode_value(val)
        assert "arrayValue" in encoded
        decoded = decode_value(encoded)
        assert decoded == val

    def test_encode_fields_roundtrip(self):
        """Test encoding and decoding a full field dict."""
        fields = {
            "name": "John Doe",
            "age": 30,
            "is_active": True,
            "score": 95.5,
            "tags": ["lead", "qualified"],
            "metadata": {"source": "web"},
            "optional": None,
        }
        encoded = encode_fields(fields)
        decoded = decode_fields(encoded)
        assert decoded == fields


class TestLeadService:
    """Tests for LeadService class."""

    def test_create_lead_returns_dict(self, sample_lead_create, mock_firestore):
        """Test that LeadService.create_lead returns a dict with lead_id."""
        mock_response = MagicMock()
        mock_response.json.return_value = {}
        mock_firestore.return_value = mock_response

        result = LeadService.create_lead(sample_lead_create)

        assert isinstance(result, dict)
        assert "lead_id" in result
        assert result["lead_id"].startswith("LEAD_")
        mock_firestore.assert_called()

    def test_get_leads_returns_list(self, mock_firestore):
        """Test that LeadService.get_leads returns a list."""
        mock_response = MagicMock()
        mock_response.json.return_value = {"documents": []}
        mock_firestore.return_value = mock_response

        leads = LeadService.get_leads()

        assert isinstance(leads, list)