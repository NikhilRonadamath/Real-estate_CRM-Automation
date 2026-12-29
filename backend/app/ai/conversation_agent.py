from app.ai.llm_client import generate_text_response
from app.ai.prompts import REAL_ESTATE_CONVERSATION_SYSTEM_PROMPT


def generate_conversation_reply(
    lead: dict,
    conversation_history: list[dict],
    ai_analysis: dict | None = None,
):
    """Generate a natural conversational reply for a WhatsApp lead.

    Uses the lead record, conversation history, and optional AI analysis
    to build the user prompt, then delegates text generation to Groq.
    """
    messages = [
        {
            "role": "system",
            "content": REAL_ESTATE_CONVERSATION_SYSTEM_PROMPT,
        }
    ]

    # Build a compact user prompt from lead context + conversation history + AI analysis.
    lead_context = (
        f"Customer name: {lead.get('name', 'Unknown')}\n"
        f"Property type: {lead.get('property_type', 'Unknown')}\n"
        f"Location: {lead.get('location', 'Unknown')}\n"
        f"Seller intent: {lead.get('seller_intent', 'Unknown')}\n"
        f"Lead score: {lead.get('lead_score', 'Unknown')}\n"
    )

    if ai_analysis:
        lead_context += (
            f"AI seller intent: {ai_analysis.get('seller_intent', 'Unknown')}\n"
            f"AI urgency: {ai_analysis.get('selling_urgency', 'Unknown')}\n"
            f"AI recommended action: {ai_analysis.get('recommended_action', 'Unknown')}\n"
            f"AI qualification: {ai_analysis.get('qualification_summary', 'Unknown')}\n"
        )

    conversation_context = "\n".join(
        f"{item.get('sender', 'unknown')}: {item.get('message', '')}"
        for item in (conversation_history or [])
    )

    user_prompt = (
        "Lead context:\n"
        f"{lead_context}\n\n"
        "Conversation history:\n"
        f"{conversation_context or '(none yet)'}\n\n"
        "Reply naturally and professionally on WhatsApp. Keep it short."
    )

    messages.append(
        {
            "role": "user",
            "content": user_prompt,
        }
    )

    return generate_text_response(
        system_prompt=REAL_ESTATE_CONVERSATION_SYSTEM_PROMPT,
        user_prompt=user_prompt,
    )