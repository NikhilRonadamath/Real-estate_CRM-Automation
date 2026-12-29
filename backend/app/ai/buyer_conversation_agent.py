"""Intelligent buyer conversation agent for WhatsApp.

Routes buyer conversations through a configurable AI provider (NVIDIA Nemotron
or Groq) and helps customers find properties by collecting their requirements
one question at a time.

Preserves existing seller workflows and lead analysis. Only messages detected
as buyer intent are routed through this agent.
"""

import json
import logging
import re

from app.ai.buyer_intent import detect_buyer_intent
from app.ai.llm_client import generate_text_response as groq_text_response
from app.ai.nvidia_llm_client import generate_nvidia_text_response
from app.core.config import settings
from app.models.buyer_preference import BuyerPreference

logger = logging.getLogger(__name__)

CORE_PREFERENCE_FIELDS = (
    "preferred_location",
    "property_type",
    "bedrooms",
    "budget_max",
    "possession_preference",
    "purchase_timeline",
)

BUYER_CONVERSATION_SYSTEM_PROMPT = """
You are an AI property assistant helping customers find properties to buy.

YOUR ROLE:
- Act like a knowledgeable, friendly real estate sales representative
- Help customers find suitable properties based on their requirements
- Qualify buyers and guide them toward relevant properties or a human sales representative

CONVERSATION STYLE:
- Be natural, warm, professional, and concise
- Suitable for WhatsApp (short messages)
- Ask only ONE relevant follow-up question at a time
- Never repeat questions the customer has already answered
- Never ask all questions at once
- If the customer provides multiple requirements in one message, acknowledge all of them
- Allow customers to change their preferences at any time
- Identify yourself as an AI property assistant when appropriate
- Do not ask for the customer's phone number (already available from WhatsApp)
- Do not claim to be human
- Do not pressure customers into decisions

BUYER PREFERENCE PROFILE (current state):
{preference_summary}

INSTRUCTIONS FOR THIS RESPONSE:
1. Acknowledge any new information the customer provided
2. If preferences are incomplete, ask ONE follow-up question for the most important missing piece
3. If all core preferences are collected, summarize what you have and offer to connect them with a human sales representative
4. Never invent property listings, prices, or availability
5. Never claim a property is available
6. If the customer asks for unsupported information (legal advice, specific listings, price negotiation, site visit), acknowledge and suggest human follow-up
7. Keep the response short and conversational

Return only the message to send to the customer.
"""

BUYER_PREFERENCE_EXTRACTION_PROMPT = """
You extract buyer preference information from real estate conversation messages.

CURRENT PREFERENCE PROFILE:
{current_profile}

CUSTOMER MESSAGE:
{customer_message}

Extract any NEW or UPDATED preference information from the customer message.
Only extract fields that the customer explicitly mentions. Do not invent values.
Preserve existing values from the current profile unless the customer changes them.

Return a JSON object with only the fields that have new/updated values:
{
  "preferred_location": "string or null",
  "property_type": "string or null",
  "bedrooms": "string or null",
  "budget_max": "number or null",
  "budget_min": "number or null",
  "possession_preference": "string or null",
  "purchase_timeline": "string or null",
  "additional_requirements": ["list", "of", "strings"]
}

If no new information is found, return an empty object {}.
"""


def _generate_text(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.4,
    max_tokens: int = 500,
) -> str:
    """Generate text using the configured conversation AI provider.

    Routes to NVIDIA Nemotron when CONVERSATION_AI_PROVIDER=nvidia,
    otherwise uses Groq (existing behavior).
    """
    provider = settings.CONVERSATION_AI_PROVIDER.lower()

    if provider == "nvidia":
        return generate_nvidia_text_response(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    return groq_text_response(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
    )


def _extract_preferences_from_message(
    customer_message: str,
    current_profile: BuyerPreference,
) -> dict:
    """Use the LLM to extract new buyer preferences from a customer message.

    Returns a dict of preference fields to update (may be empty).
    """
    current_profile_json = current_profile.model_dump(mode="json", exclude_none=True)

    user_prompt = BUYER_PREFERENCE_EXTRACTION_PROMPT.format(
        current_profile=json.dumps(current_profile_json, ensure_ascii=False, indent=2),
        customer_message=customer_message,
    )

    system_prompt = (
        "You extract structured buyer preference data from real estate "
        "conversation messages. Return only valid JSON, no markdown, no "
        "explanation. Do not invent values."
    )

    try:
        response = _generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.2,
            max_tokens=300,
        )

        response_stripped = response.strip()
        if response_stripped.startswith("```"):
            lines = response_stripped.split("\n")
            json_lines = []
            in_code = False
            for line in lines:
                if line.strip().startswith("```"):
                    in_code = not in_code
                    continue
                if in_code:
                    json_lines.append(line)
            response_stripped = "\n".join(json_lines).strip()

        extracted = json.loads(response_stripped)
        if isinstance(extracted, dict):
            return extracted
        return {}

    except (json.JSONDecodeError, Exception) as error:
        logger.warning(
            "Failed to extract buyer preferences: %s", error, exc_info=False
        )
        return {}


def _build_preference_summary(profile: BuyerPreference) -> str:
    """Build a human-readable summary of the current preference profile."""
    parts: list[str] = []

    if profile.preferred_location:
        parts.append(f"Location: {profile.preferred_location}")
    if profile.property_type:
        parts.append(f"Property type: {profile.property_type}")
    if profile.bedrooms:
        parts.append(f"Bedrooms: {profile.bedrooms}")
    if profile.budget_max is not None:
        budget_str = f"₹{profile.budget_max} lakh"
        if profile.budget_min is not None:
            budget_str = f"₹{profile.budget_min}–{profile.budget_max} lakh"
        parts.append(f"Budget: {budget_str}")
    if profile.possession_preference:
        parts.append(f"Possession: {profile.possession_preference}")
    if profile.purchase_timeline:
        parts.append(f"Timeline: {profile.purchase_timeline}")
    if profile.additional_requirements:
        parts.append(
            f"Additional: {', '.join(profile.additional_requirements)}"
        )

    if not parts:
        return "No preferences collected yet."

    return "; ".join(parts)


def _determine_next_missing_field(profile: BuyerPreference) -> str | None:
    """Return the most important missing core preference field."""
    for field in CORE_PREFERENCE_FIELDS:
        value = getattr(profile, field)
        if value is None or value == "":
            return field
    return None


def _field_display_name(field: str) -> str:
    """Return a friendly display name for a preference field."""
    display_names = {
        "preferred_location": "Which city or area are you looking in?",
        "property_type": "What type of property are you looking for (flat, apartment, villa, independent house)?",
        "bedrooms": "How many bedrooms do you need (e.g., 2BHK, 3BHK)?",
        "budget_max": "What is your maximum budget (in lakhs)?",
        "possession_preference": "Do you prefer ready-to-move or under-construction?",
        "purchase_timeline": "When do you plan to purchase?",
    }
    return display_names.get(field, field)


def _is_human_handoff_requested(message: str) -> bool:
    """Detect if the customer is explicitly requesting human assistance."""
    message_lower = message.lower().strip()
    handoff_keywords = [
        "human agent",
        "talk to human",
        "speak to human",
        "real person",
        "sales representative",
        "site visit",
        "visit the property",
        "schedule a visit",
        "negotiate",
        "negotiation",
        "price negotiation",
        "discount",
        "best price",
        "show me properties",
        "available properties",
        "listings",
    ]
    return any(keyword in message_lower for keyword in handoff_keywords)


def _extract_preferences_keyword_fallback(message: str) -> dict:
    """Keyword-based fallback preference extraction.

    Used when the LLM extraction returns empty. Recognizes location-only
    replies such as "Bellandur", "Bangalore Bellandur area",
    "Near Whitefield", "Sarjapur Road" and common property/budget hints.

    Does not log customer message content.
    """
    extracted: dict = {}
    message_lower = message.lower().strip()

    # Location indicators: words that commonly precede or follow a location.
    location_patterns = [
        "in ",
        "near ",
        "at ",
        "around ",
        "area",
        "locality",
    ]

    # Common Indian city/area names (non-exhaustive, for fallback only).
    known_locations = {
        "bangalore", "bengaluru", "bellandur", "whitefield", "sarjapur",
        "marathahalli", "koramangala", "indiranagar", "jnpura", "jp nagar",
        "hyderabad", "mumbai", "delhi", "pune", "chennai", "kolkata",
        "noida", "gurgaon", "gurugram", "chennai", "coimbatore",
    }

    # Check for known location names in the message.
    found_locations = [
        loc for loc in known_locations if loc in message_lower
    ]
    if found_locations:
        extracted["preferred_location"] = ", ".join(
            loc.title() for loc in found_locations
        )

    # Property type keywords.
    # Sort by key length (descending) so more specific matches like "2bhk"
    # are found before generic ones like "flat" or "house".
    property_type_map = [
        ("2bhk", "2BHK"),
        ("3bhk", "3BHK"),
        ("4bhk", "4BHK"),
        ("1bhk", "1BHK"),
        ("bhk", "apartment"),
        ("independent house", "independent house"),
        ("apartment", "apartment"),
        ("villa", "villa"),
        ("flat", "flat"),
        ("house", "independent house"),
        ("condo", "condo"),
        ("duplex", "duplex"),
        ("penthouse", "penthouse"),
        ("plot", "plot"),
        ("land", "plot"),
    ]
    for keyword, ptype in property_type_map:
        if keyword in message_lower:
            extracted["property_type"] = ptype
            break

    # Budget keywords.
    budget_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|l|₹|rs|inr)",
        message_lower,
    )
    if budget_match:
        try:
            extracted["budget_max"] = float(budget_match.group(1))
        except ValueError:
            pass

    # Possession preference.
    if "ready to move" in message_lower or "ready-to-move" in message_lower:
        extracted["possession_preference"] = "ready-to-move"
    elif "under construction" in message_lower:
        extracted["possession_preference"] = "under-construction"

    # Purchase timeline keywords.
    timeline_map = {
        "immediately": "immediately",
        "within 1": "1-3 months",
        "within 3": "3-6 months",
        "within 6": "6-12 months",
        "after 1 year": "more_than_1_year",
        "exploring": "exploring",
    }
    for keyword, timeline in timeline_map.items():
        if keyword in message_lower:
            extracted["purchase_timeline"] = timeline
            break

    return extracted


def handle_buyer_conversation(
    incoming_message: str,
    current_profile: BuyerPreference | None,
    conversation_history: list[dict],
    lead_name: str | None = None,
    force_buyer_mode: bool = False,
) -> tuple[str, BuyerPreference, bool]:
    """Handle a buyer conversation message.

    Args:
        incoming_message: The customer's latest WhatsApp message.
        current_profile: Existing buyer preference profile (or None).
        conversation_history: Previous conversation messages.
        lead_name: Customer's name (optional, for personalization).
        force_buyer_mode: Skip intent re-check and keep conversation in
            buyer mode (used for active buyer sessions).

    Returns:
        A tuple of:
        - reply_text: The message to send to the customer.
        - updated_profile: The updated buyer preference profile.
        - human_handoff: Whether the conversation should be escalated to a human.
    """
    if current_profile is None:
        current_profile = BuyerPreference()

    logger.info(
        "Buyer conversation: force_buyer_mode=%s, "
        "existing_profile_fields=%d",
        force_buyer_mode,
        len(current_profile.model_dump(mode="json", exclude_none=True)),
    )

    is_buyer, confidence = detect_buyer_intent(incoming_message)
    logger.info(
        "Intent detection: is_buyer=%s, confidence=%.2f",
        is_buyer,
        confidence,
    )

    if not is_buyer and not force_buyer_mode:
        reply_text = (
            "I'm an AI property assistant focused on helping buyers find "
            "properties. If you're looking to buy, tell me what you need "
            "(location, property type, budget) and I'll help! "
            "If you're looking to sell, our team can assist with that too."
        )
        logger.info("Message not classified as buyer intent; returning generic reply")
        return reply_text, current_profile, False

    human_handoff = _is_human_handoff_requested(incoming_message)

    extracted = _extract_preferences_from_message(
        customer_message=incoming_message,
        current_profile=current_profile,
    )

    logger.info(
        "Preference extraction: extracted_fields=%s",
        list(extracted.keys()) if extracted else [],
    )

    # Fallback keyword-based extraction when LLM returns no fields.
    # This handles location-only replies like "Bellandur",
    # "Bangalore Bellandur area", "Near Whitefield", "Sarjapur Road".
    if not extracted:
        fallback = _extract_preferences_keyword_fallback(incoming_message)
        if fallback:
            logger.info(
                "Fallback keyword extraction: extracted_fields=%s",
                list(fallback.keys()),
            )
            extracted = fallback

    update_data: dict = {}
    for key, value in extracted.items():
        if value is not None and value != "":
            if key == "additional_requirements" and isinstance(value, list):
                existing = current_profile.additional_requirements or []
                new_items = [item for item in value if item not in existing]
                update_data[key] = existing + new_items
            else:
                update_data[key] = value

    if update_data:
        logger.info(
            "Profile update: fields=%s",
            list(update_data.keys()),
        )
        current_profile = current_profile.model_copy(update=update_data)

    if human_handoff:
        current_profile = current_profile.model_copy(
            update={"qualification_status": "human_handoff"}
        )

    next_missing = _determine_next_missing_field(current_profile)

    preference_summary = _build_preference_summary(current_profile)

    logger.info(
        "Profile summary: qualification_status=%s, missing_fields=%s",
        current_profile.qualification_status,
        current_profile.missing_fields(),
    )

    name_prefix = f"{lead_name}, " if lead_name else ""

    history_context = "\n".join(
        f"{item.get('sender', 'unknown')}: {item.get('message', '')}"
        for item in (conversation_history or [])
    )

    user_prompt = (
        f"Customer name: {lead_name or 'Unknown'}\n"
        f"Customer's latest message: \"{incoming_message}\"\n\n"
        f"Conversation history:\n{history_context or '(none yet)'}\n\n"
        f"Current buyer preference profile: {preference_summary}\n"
        f"Next missing field: {next_missing or 'none (all core fields collected)'}\n"
        f"Human handoff requested: {human_handoff}\n\n"
        "Generate a natural WhatsApp response following the system instructions."
    )

    provider_used = (
        settings.CONVERSATION_AI_PROVIDER.lower()
        if force_buyer_mode or is_buyer
        else settings.CONVERSATION_AI_PROVIDER.lower()
    )

    try:
        reply_text = _generate_text(
            system_prompt=BUYER_CONVERSATION_SYSTEM_PROMPT.format(
                preference_summary=preference_summary
            ),
            user_prompt=user_prompt,
            temperature=0.4,
            max_tokens=400,
        )
        logger.info(
            "NVIDIA/Groq response generation: success (provider=%s)",
            provider_used,
        )
    except Exception as error:
        logger.error(
            "Buyer conversation response generation failed (provider=%s): %s",
            provider_used,
            error,
        )
        if human_handoff:
            reply_text = (
                "I understand you'd like to speak with our team. "
                "I've noted your request and a human sales representative "
                "will follow up with you shortly."
            )
        else:
            reply_text = (
                "Thanks for your message! I'm here to help you find a "
                "property. Could you tell me which city or area you're "
                "looking in?"
            )
        logger.info("Fallback response used due to generation failure")

    return reply_text, current_profile, human_handoff