import uuid
from datetime import datetime, timezone

from app.core.config import settings
from app.integrations.firebase import DOCUMENTS_URL, firestore_request
from app.models.lead import LeadCreate
from app.services.whatsapp_service import send_welcome_message


COLLECTION = settings.FIREBASE_COLLECTION


def encode_value(value):
    if value is None:
        return {"nullValue": None}
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    if isinstance(value, str):
        return {"stringValue": value}
    if isinstance(value, dict):
        return {"mapValue": {"fields": encode_fields(value)}}
    if isinstance(value, list):
        return {
            "arrayValue": {
                "values": [encode_value(item) for item in value]
            }
        }

    raise ValueError(
        f"Unsupported Firestore value: {type(value).__name__}"
    )


def encode_fields(data: dict) -> dict:
    return {
        key: encode_value(value)
        for key, value in data.items()
    }


def decode_value(value):
    for key, decoded in value.items():
        if key == "nullValue":
            return None

        if key == "integerValue":
            return int(decoded)

        if key == "doubleValue":
            return float(decoded)

        if key in {
            "stringValue",
            "booleanValue",
            "timestampValue",
        }:
            return decoded

        if key == "mapValue":
            return decode_fields(
                decoded.get("fields", {})
            )

        if key == "arrayValue":
            return [
                decode_value(item)
                for item in decoded.get("values", [])
            ]

        if key == "geoPointValue":
            return decoded

    return None


def decode_fields(fields: dict) -> dict:
    return {
        key: decode_value(value)
        for key, value in fields.items()
    }


def create_lead(lead_data: dict) -> dict:
    # Generate a unique lead ID.
    lead_id = f"LEAD_{uuid.uuid4().hex[:12].upper()}"

    now = (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )

    # Add system-generated fields.
    lead_data.update(
        {
            "lead_id": lead_id,
            "status": "new",
            "source": "website_form",
            "seller_intent": "unknown",
            "lead_score": 0,
            "ai_enabled": False,
            "created_at": now,
            "updated_at": now,

            # Communication settings.
            "preferred_channel": "whatsapp",
            "whatsapp_opt_in": False,
            "consent_source": None,
            "consent_recorded_at": None,
            "do_not_contact": False,

            # Recovery tracking.
            "recovery_attempts": 0,
            "retry_count": 0,
            "recovery_status": "not_started",
            "last_contacted_at": None,
            "next_contact_at": None,

            # AI configuration.
            "ai_status": "ready",
        }
    )

    # Step 1: Save the lead to Firestore.
    firestore_request(
        "POST",
        f"{DOCUMENTS_URL}/{COLLECTION}",
        params={"documentId": lead_id},
        json={"fields": encode_fields(lead_data)},
    )

    print(
        f"Lead {lead_id} created successfully. "
        "Starting WhatsApp communication..."
    )

    # Step 2: Automatically send WhatsApp welcome message.
    whatsapp_result = None

    try:
        whatsapp_result = send_welcome_message(
            name=lead_data["name"],
            phone=lead_data["phone"],
        )

        print(
            f"WhatsApp result for {lead_id}: "
            f"{whatsapp_result}"
        )

    except Exception as error:
        # Don't fail lead registration if WhatsApp fails.
        print(
            f"WhatsApp message failed for {lead_id}: "
            f"{error}"
        )

    # Step 3: Return the lead creation result.
    return {
        "success": True,
        "message": "Lead registered successfully",
        "lead_id": lead_id,
        "whatsapp": whatsapp_result,
    }


def create_lead_from_whatsapp(
    phone: str,
    message: str,
    intent: str = "unknown",
) -> dict:
    """Create a new lead from an inbound WhatsApp message.

    Creates a minimal lead record when no existing lead is found
    for the sender's phone number.

    Args:
        phone: The sender's WhatsApp phone number (normalized).
        message: The incoming WhatsApp message text.
        intent: The detected intent ("buyer", "seller", or "unknown").

    Returns:
        A dict with the created lead data including lead_id.
    """
    # Generate a unique lead ID.
    lead_id = f"LEAD_{uuid.uuid4().hex[:12].upper()}"

    now = (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )

    # Build minimal lead data from WhatsApp message.
    lead_data = {
        "name": "WhatsApp Customer",
        "email": "",
        "phone": phone,
        "property_type": "",
        "location": "",
        "estimated_value": None,
        "selling_timeline": "",
        "motivation": message[:500] if message else "",
        "preferred_channel": "whatsapp",
        "whatsapp_opt_in": False,
        "sms_opt_in": False,
        "email_opt_in": False,
        "outreach_consent": False,
        "do_not_contact": False,
        "lead_type": intent,
        "seller_intent": intent,
        "lead_source": "whatsapp",
    }

    # Add system-generated fields.
    lead_data.update(
        {
            "lead_id": lead_id,
            "status": "new",
            "source": "whatsapp",
            "ai_enabled": False,
            "created_at": now,
            "updated_at": now,

            # Communication settings.
            "whatsapp_opt_in": False,
            "consent_source": None,
            "consent_recorded_at": None,
            "do_not_contact": False,

            # Recovery tracking.
            "recovery_attempts": 0,
            "retry_count": 0,
            "recovery_status": "not_started",
            "last_contacted_at": None,
            "next_contact_at": None,

            # AI configuration.
            "ai_status": "ready",
        }
    )

    # Save the lead to Firestore.
    firestore_request(
        "POST",
        f"{DOCUMENTS_URL}/{COLLECTION}",
        params={"documentId": lead_id},
        json={"fields": encode_fields(lead_data)},
    )

    print(
        f"Lead {lead_id} created from WhatsApp message. "
        f"Intent: {intent}"
    )

    return {
        "success": True,
        "message": "Lead created from WhatsApp message",
        "lead_id": lead_id,
        "lead_type": intent,
        "phone": phone,
    }


def get_leads() -> list[dict]:
    leads = []
    page_token = None

    while True:
        params = {"pageSize": 100}

        if page_token:
            params["pageToken"] = page_token

        response = firestore_request(
            "GET",
            f"{DOCUMENTS_URL}/{COLLECTION}",
            params=params,
        )

        page = response.json()

        for document in page.get("documents", []):
            lead = decode_fields(
                document.get("fields", {})
            )

            lead_id = (
                lead.get("lead_id")
                or document.get("name", "").rsplit("/", 1)[-1]
            )

            lead.setdefault("lead_id", lead_id)
            lead["id"] = lead_id
            leads.append(lead)

        page_token = page.get("nextPageToken")

        if not page_token:
            return leads

def find_lead_by_phone(phone: str):
    """
    Find a lead using a WhatsApp or regular phone number.
    """

    # Remove the WhatsApp prefix from the incoming Twilio number.
    normalized_phone = phone.replace("whatsapp:", "").strip()

    # Check all leads stored in Firestore.
    leads = get_leads()

    for lead in leads:
        lead_phone = str(lead.get("phone", "")).strip()

        # Remove the prefix if it exists in the stored number.
        lead_phone = lead_phone.replace("whatsapp:", "")

        if lead_phone == normalized_phone:
            return lead

    return None

def get_lead(lead_id: str):
    response = firestore_request(
        "GET",
        f"{DOCUMENTS_URL}/{COLLECTION}/{lead_id}",
    )

    document = response.json()

    lead = decode_fields(
        document.get("fields", {})
    )

    lead_id_value = (
        lead.get("lead_id")
        or document.get("name", "").rsplit("/", 1)[-1]
    )

    lead.setdefault("lead_id", lead_id_value)
    lead["id"] = lead_id_value

    return lead

def get_lead_by_phone(phone: str):
    """Find a lead using its registered phone number."""

    # Normalize WhatsApp format.
    normalized_phone = phone.replace("whatsapp:", "").strip()

    leads = get_leads()

    for lead in leads:
        lead_phone = str(lead.get("phone", "")).strip()

        if lead_phone == normalized_phone:
            return lead

    return None

def update_lead(lead_id: str, updates: dict):
    """Update selected fields for an existing lead."""

    now = (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )

    updates["updated_at"] = now

    response = firestore_request(
        "PATCH",
        f"{DOCUMENTS_URL}/{COLLECTION}/{lead_id}",
        json={
            "fields": encode_fields(updates),
        },
    )

    document = response.json()

    updated_lead = decode_fields(
        document.get("fields", {})
    )

    updated_lead.setdefault("lead_id", lead_id)

    return updated_lead

class LeadService:
    @staticmethod
    def create_lead(lead: LeadCreate):
        return create_lead(lead.model_dump())

    @staticmethod
    def get_leads():
        return get_leads()

    @staticmethod
    def get_lead(lead_id: str):
        return get_lead(lead_id)

    @staticmethod
    def find_lead_by_phone(phone: str):
        return find_lead_by_phone(phone)