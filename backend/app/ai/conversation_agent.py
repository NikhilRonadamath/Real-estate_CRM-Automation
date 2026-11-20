from app.ai.llm_client import generate_text_response
from app.ai.prompts import REAL_ESTATE_CONVERSATION_SYSTEM_PROMPT


def generate_conversation_reply(
    lead: dict,
    conversation_history: list[dict],
):
    # Keep your existing conversation-building logic here.

    # Example:
    messages = [
        {
            "role": "system",
            "content": REAL_ESTATE_CONVERSATION_SYSTEM_PROMPT,
        }
    ]

    # Add your existing lead context / AI analysis here.

    for message in conversation_history:
        messages.append(message)

    return generate_text_response(messages)