def send_whatsapp_message(phone: str, message_body: str) -> dict:
    """Send a WhatsApp message using Twilio."""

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

    client = Client(
        settings.TWILIO_ACCOUNT_SID,
        settings.TWILIO_AUTH_TOKEN,
    )

    message = client.messages.create(
        from_=settings.TWILIO_WHATSAPP_FROM,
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