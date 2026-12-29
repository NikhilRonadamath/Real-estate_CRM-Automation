"""Buyer preference profile model.

Tracks the information collected from a property buyer during a
WhatsApp conversation. Fields are updated only when the customer
provides explicit information; missing values remain null.
"""

from typing import Optional

from pydantic import BaseModel, Field


class BuyerPreference(BaseModel):
    """Structured buyer preference profile collected during conversation."""

    intent: str = Field(default="buy", description="Always 'buy' for buyer conversations")

    preferred_location: Optional[str] = Field(
        default=None,
        description="City, area, or locality the buyer prefers",
    )

    property_type: Optional[str] = Field(
        default=None,
        description="Flat, apartment, villa, independent house, plot, etc.",
    )

    bedrooms: Optional[str] = Field(
        default=None,
        description="Number of bedrooms (e.g., '2BHK', '3BHK')",
    )

    budget_min: Optional[float] = Field(
        default=None,
        description="Minimum budget in INR lakhs",
    )

    budget_max: Optional[float] = Field(
        default=None,
        description="Maximum budget in INR lakhs",
    )

    possession_preference: Optional[str] = Field(
        default=None,
        description="Ready-to-move or under-construction",
    )

    purchase_timeline: Optional[str] = Field(
        default=None,
        description="When the buyer plans to purchase",
    )

    additional_requirements: list[str] = Field(
        default_factory=list,
        description="Any other requirements mentioned by the buyer",
    )

    qualification_status: str = Field(
        default="in_progress",
        description="in_progress, qualified, or human_handoff",
    )

    def is_complete(self) -> bool:
        """Return True if all core preference fields have been collected."""
        return all(
            [
                self.preferred_location,
                self.property_type,
                self.bedrooms,
                self.budget_max is not None,
                self.possession_preference,
                self.purchase_timeline,
            ]
        )

    def missing_fields(self) -> list[str]:
        """Return a list of core preference fields that are still missing."""
        missing: list[str] = []

        if not self.preferred_location:
            missing.append("preferred_location")
        if not self.property_type:
            missing.append("property_type")
        if not self.bedrooms:
            missing.append("bedrooms")
        if self.budget_max is None:
            missing.append("budget_max")
        if not self.possession_preference:
            missing.append("possession_preference")
        if not self.purchase_timeline:
            missing.append("purchase_timeline")

        return missing

    def model_copy_for_storage(self) -> dict:
        """Return a dict suitable for storing in Firestore."""
        return self.model_dump(mode="json", exclude_none=True)
