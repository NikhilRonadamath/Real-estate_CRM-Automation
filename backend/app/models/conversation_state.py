"""Conversation state model for Firebase persistence.

Tracks the intent, phase, and processing status of a WhatsApp
conversation so that follow-up messages preserve context and
duplicate webhook processing is prevented.
"""

from typing import Optional

from pydantic import BaseModel, Field


class ConversationState(BaseModel):
    """Persistent conversation state stored in the lead document."""

    intent: str = Field(
        default="unknown",
        description="buyer, seller, or unknown",
    )

    phase: str = Field(
        default="greeting",
        description="greeting, qualifying, collecting_preferences, "
        "qualified, human_handoff, completed",
    )

    status: str = Field(
        default="received",
        description="received, processing, completed, failed",
    )

    collected_preferences: dict = Field(
        default_factory=dict,
        description="Buyer/seller preference fields already collected",
    )

    confirmed_preferences: dict = Field(
        default_factory=dict,
        description="Seller preferences confirmed by the customer "
        "(e.g., property type, location, timeline)",
    )

    answered_questions: list[str] = Field(
        default_factory=list,
        description="Qualification questions already answered by "
        "the customer, to avoid repeating them",
    )

    last_question_field: Optional[str] = Field(
        default=None,
        description="Last preference field the assistant asked about, "
        "to avoid repeating questions",
    )

    qualification_status: str = Field(
        default="in_progress",
        description="in_progress, qualified, human_handoff",
    )

    human_handoff_requested: bool = Field(
        default=False,
        description="Whether the customer requested human assistance",
    )

    updated_at: Optional[str] = Field(
        default=None,
        description="ISO timestamp of last state update",
    )

    def is_active_buyer_session(self) -> bool:
        """Return True if this is an active buyer conversation."""
        return (
            self.intent == "buyer"
            and self.qualification_status == "in_progress"
            and not self.human_handoff_requested
        )

    def is_active_seller_session(self) -> bool:
        """Return True if this is an active seller conversation."""
        return (
            self.intent == "seller"
            and self.qualification_status == "in_progress"
            and not self.human_handoff_requested
        )

    def model_copy_for_storage(self) -> dict:
        """Return a dict suitable for storing in Firestore."""
        return self.model_dump(mode="json", exclude_none=True)
