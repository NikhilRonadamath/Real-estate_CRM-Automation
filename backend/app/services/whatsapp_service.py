from twilio.rest import Client

from app.core.config import settings


def format_whatsapp_number(phone: str) -> str:
    """Format a phone number for Twilio WhatsApp."""

    phone = phone.strip()

    if phone.startswith("whatsapp:"):
        return phone

    return f"whatsapp:{phone}"


def get_twilio_client() -> Client:
    """Create and return a Twilio client."""

    if not all(
        [
            settings.TWILIO_ACCOUNT_SID,
            settings.TWILIO_AUTH_TOKEN,
            settings.TWILIO_WHATSAPP_FROM,
        ]
    ):
        raise RuntimeError(
            "Twilio WhatsApp credentials are not fully configured."
        )

    return Client(
        settings.TWILIO_ACCOUNT_SID,
        settings.TWILIO_AUTH_TOKEN,
    )


def send_whatsapp_message(
    phone: str,
    message_body: str,
) -> dict:
    """Send a WhatsApp message using Twilio."""

    client = get_twilio_client()

    message = client.messages.create(
        from_=format_whatsapp_number(
            settings.TWILIO_WHATSAPP_FROM
        ),
        to=format_whatsapp_number(phone),
        body=message_body,
    )

    print(
        f"WhatsApp message sent. "
        f"SID: {message.sid}, Status: {message.status}"
    )

    return {
        "message_sid": message.sid,
        "status": message.status,
    }


def send_welcome_message(
    name: str,
    phone: str,
) -> dict:
    """Send an automatic WhatsApp welcome message to a new lead."""

    message_body = (
        f"Hi {name}! 👋\n\n"
        "Thank you for contacting our Real Estate team. "
        "We have received your property details.\n\n"
        "Our AI assistant is here to help you with your property journey. "
        "What would you like to discuss about your property?"
    )

    return send_whatsapp_message(
        phone=phone,
        message_body=message_body,
    )