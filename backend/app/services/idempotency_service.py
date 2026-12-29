"""Atomic MessageSid idempotency service using Firebase.

Prevents duplicate Twilio webhook processing by atomically
checking and claiming a MessageSid before processing begins.
Processing states: received, processing, completed, failed.
"""

import logging

from app.integrations.firebase import DOCUMENTS_URL, firestore_request
from app.services.lead_service import encode_fields

logger = logging.getLogger(__name__)

IDEMPOTENCY_COLLECTION = "webhook_idempotency"

# Processing states
STATE_RECEIVED = "received"
STATE_PROCESSING = "processing"
STATE_COMPLETED = "completed"
STATE_FAILED = "failed"


def check_and_claim_message_sid(message_sid: str) -> str | None:
    """Atomically check if a MessageSid has been processed and claim it.

    Uses Firebase document creation with the MessageSid as the document ID.
    If the document already exists, returns the existing status (duplicate).
    If creation succeeds, returns None (new message, claimed for processing).

    Args:
        message_sid: Twilio MessageSid from the webhook payload.

    Returns:
        None if the message is new and claimed for processing.
        A status string ("received", "processing", "completed", "failed")
        if the message was already seen (duplicate).
    """
    if not message_sid:
        logger.warning("Empty MessageSid received; cannot enforce idempotency")
        return None

    try:
        # Attempt to create the idempotency record atomically.
        # If the documentId already exists, Firestore returns an error.
        firestore_request(
            "POST",
            f"{DOCUMENTS_URL}/{IDEMPOTENCY_COLLECTION}",
            params={"documentId": message_sid},
            json={
                "fields": encode_fields(
                    {
                        "message_sid": message_sid,
                        "status": STATE_RECEIVED,
                        "created_at": _now(),
                        "updated_at": _now(),
                    }
                )
            },
        )

        logger.info(
            "MessageSid claimed: %s (new message)",
            message_sid[-8:] if message_sid else "unknown",
        )
        return None

    except RuntimeError as error:
        # Document likely already exists (duplicate webhook delivery).
        # Try to read the existing status for logging.
        existing_status = _get_existing_status(message_sid)
        logger.warning(
            "Duplicate MessageSid detected: %s (existing status=%s)",
            message_sid[-8:] if message_sid else "unknown",
            existing_status,
        )
        return existing_status


def update_message_sid_status(message_sid: str, new_status: str) -> None:
    """Update the processing status of a claimed MessageSid.

    Args:
        message_sid: Twilio MessageSid.
        new_status: One of received, processing, completed, failed.
    """
    if not message_sid:
        return

    try:
        firestore_request(
            "PATCH",
            f"{DOCUMENTS_URL}/{IDEMPOTENCY_COLLECTION}/{message_sid}",
            params={
                "updateMask.fieldPaths": ["status", "updated_at"]
            },
            json={
                "fields": encode_fields(
                    {
                        "status": new_status,
                        "updated_at": _now(),
                    }
                )
            },
        )
        logger.info(
            "MessageSid status updated: %s -> %s",
            message_sid[-8:] if message_sid else "unknown",
            new_status,
        )
    except Exception as error:
        logger.error(
            "Failed to update MessageSid status: %s", error, exc_info=False
        )


def _get_existing_status(message_sid: str) -> str | None:
    """Read the existing status of a MessageSid (for duplicate detection)."""
    try:
        response = firestore_request(
            "GET",
            f"{DOCUMENTS_URL}/{IDEMPOTENCY_COLLECTION}/{message_sid}",
        )
        data = response.json()
        fields = data.get("fields", {})
        status_field = fields.get("status", {})
        return status_field.get("stringValue")
    except Exception:
        return None


def record_outbound_message(
    inbound_message_sid: str,
    outbound_message_sid: str | None,
    delivery_status: str,
    error_message: str | None = None,
) -> None:
    """Record outbound Twilio delivery status for an inbound message.

    Tracks the outbound MessageSid separately from the inbound MessageSid
    to enable delivery reconciliation and prevent duplicate sends.

    Args:
        inbound_message_sid: The Twilio MessageSid of the incoming webhook.
        outbound_message_sid: The Twilio MessageSid of the outbound reply,
            or None if sending failed.
        delivery_status: One of "accepted", "rejected", "timeout",
            "unknown", "failed".
        error_message: Optional error description for failed deliveries.
    """
    if not inbound_message_sid:
        return

    try:
        # Read the existing idempotency record to update it.
        response = firestore_request(
            "GET",
            f"{DOCUMENTS_URL}/{IDEMPOTENCY_COLLECTION}/{inbound_message_sid}",
        )
        data = response.json()
        fields = data.get("fields", {})

        # Extract existing values.
        def _get_field(key: str) -> str | None:
            field = fields.get(key, {})
            if isinstance(field, dict):
                return field.get("stringValue")
            return None

        update_fields = {
            "status": STATE_COMPLETED,
            "outbound_message_sid": outbound_message_sid or "",
            "outbound_delivery_status": delivery_status,
            "outbound_error": error_message or "",
            "updated_at": _now(),
        }

        # Preserve existing fields that aren't being updated.
        for key in ("message_sid", "created_at"):
            val = _get_field(key)
            if val is not None:
                update_fields[key] = val

        firestore_request(
            "PATCH",
            f"{DOCUMENTS_URL}/{IDEMPOTENCY_COLLECTION}/{inbound_message_sid}",
            params={
                "updateMask.fieldPaths": list(update_fields.keys())
            },
            json={
                "fields": encode_fields(update_fields)
            },
        )
        logger.info(
            "Outbound delivery recorded: inbound=%s outbound=%s status=%s",
            inbound_message_sid[-8:] if inbound_message_sid else "unknown",
            outbound_message_sid[-8:] if outbound_message_sid else "none",
            delivery_status,
        )
    except Exception as error:
        logger.error(
            "Failed to record outbound delivery: %s", error, exc_info=False
        )


def get_outbound_delivery_status(inbound_message_sid: str) -> dict | None:
    """Retrieve the outbound delivery status for an inbound MessageSid.

    Returns a dict with keys: outbound_message_sid, outbound_delivery_status,
    outbound_error, or None if not found.
    """
    if not inbound_message_sid:
        return None

    try:
        response = firestore_request(
            "GET",
            f"{DOCUMENTS_URL}/{IDEMPOTENCY_COLLECTION}/{inbound_message_sid}",
        )
        data = response.json()
        fields = data.get("fields", {})

        def _get_field(key: str) -> str | None:
            field = fields.get(key, {})
            if isinstance(field, dict):
                return field.get("stringValue")
            return None

        return {
            "outbound_message_sid": _get_field("outbound_message_sid"),
            "outbound_delivery_status": _get_field("outbound_delivery_status"),
            "outbound_error": _get_field("outbound_error"),
            "status": _get_field("status"),
        }
    except Exception:
        return None


def _now() -> str:
    from datetime import datetime, timezone

    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )
