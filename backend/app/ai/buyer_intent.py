"""Buyer intent detection for WhatsApp messages.

Detects whether an incoming message indicates a customer is looking
to buy a property, without relying on exact string matching.

Uses keyword scoring across multiple semantic categories:
- Buying intent verbs (buy, purchase, looking for, need, want)
- Property types (flat, apartment, villa, 2BHK, 3BHK, house, plot)
- Location hints (in, near, at)
- Budget hints (under, below, lakhs, crore, budget, price)

Returns a boolean flag and a confidence score (0.0 to 1.0).

Does not log customer message content.
"""

import logging
import re

logger = logging.getLogger(__name__)

# Keywords that indicate a buying intent (score weight 1.0 each)
BUYING_INTENT_KEYWORDS = {
    "buy",
    "buying",
    "purchase",
    "purchasing",
    "looking for",
    "looking to buy",
    "need a",
    "need",
    "want a",
    "want",
    "searching for",
    "search",
    "find",
    "find me",
    "show me",
    "show",
}

# Property type keywords (score weight 1.0 each)
PROPERTY_TYPE_KEYWORDS = {
    "flat",
    "apartment",
    "villa",
    "bhk",
    "1bhk",
    "2bhk",
    "3bhk",
    "4bhk",
    "house",
    "independent house",
    "plot",
    "land",
    "property",
    "properties",
    "home",
    "residence",
    "condo",
    "duplex",
    "penthouse",
}

# Location indicator keywords (score weight 0.5 each)
LOCATION_KEYWORDS = {
    "in",
    "near",
    "at",
    "around",
    "locality",
    "area",
    "city",
}

# Budget indicator keywords (score weight 0.5 each)
BUDGET_KEYWORDS = {
    "under",
    "below",
    "within",
    "lakhs",
    "lakh",
    "crore",
    "budget",
    "price",
    "cost",
    "afford",
    "₹",
    "rs",
    "inr",
}

# Threshold: total score >= 1.5 indicates buyer intent
BUYER_INTENT_THRESHOLD = 1.5


def _score_message(message_lower: str) -> float:
    """Score a message for buyer intent based on keyword presence.

    Uses word-boundary matching to avoid false positives from substring
    matches (e.g., "land" inside "bellandur").
    """
    score = 0.0

    for keyword in BUYING_INTENT_KEYWORDS:
        if re.search(r"\b" + re.escape(keyword) + r"\b", message_lower):
            score += 1.0

    for keyword in PROPERTY_TYPE_KEYWORDS:
        if re.search(r"\b" + re.escape(keyword) + r"\b", message_lower):
            score += 1.0

    for keyword in LOCATION_KEYWORDS:
        if re.search(r"\b" + re.escape(keyword) + r"\b", message_lower):
            score += 0.5

    for keyword in BUDGET_KEYWORDS:
        if re.search(r"\b" + re.escape(keyword) + r"\b", message_lower):
            score += 0.5

    return score


def detect_buyer_intent(message: str) -> tuple[bool, float]:
    """Detect whether a message indicates buyer intent.

    Args:
        message: The incoming WhatsApp message text.

    Returns:
        A tuple of (is_buyer: bool, confidence: float).
        confidence is a raw score that can be used for ranking.
    """
    if not message or not message.strip():
        return False, 0.0

    message_lower = message.strip().lower()
    score = _score_message(message_lower)

    is_buyer = score >= BUYER_INTENT_THRESHOLD
    confidence = min(score / 5.0, 1.0)  # Normalize to 0.0-1.0 range

    logger.info(
        "Intent detection: score=%.2f, threshold=%.2f, is_buyer=%s, "
        "message_length=%d",
        score,
        BUYER_INTENT_THRESHOLD,
        is_buyer,
        len(message) if message else 0,
    )

    return is_buyer, confidence
