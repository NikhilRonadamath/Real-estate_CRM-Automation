"""Integration tests for lead API endpoints."""
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


class TestHealthEndpoints:
    """Tests for health check endpoints."""

    def test_root_endpoint(self):
        """Test root endpoint returns app info."""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "application" in data
        assert "version" in data
        assert data["status"] == "running"

    def test_health_endpoint(self):
        """Test health endpoint."""
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {"status": "healthy"}

    @patch("app.integrations.firebase.check_firestore_connection")
    def test_firebase_health_endpoint(self, mock_check):
        """Test Firebase health endpoint."""
        mock_check.return_value = {"connected": True, "project_id": "test-project"}
        response = client.get("/api/firebase-health")
        assert response.status_code == 200
        assert response.json()["connected"] is True