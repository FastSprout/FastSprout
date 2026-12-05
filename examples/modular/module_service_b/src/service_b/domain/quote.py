"""Accept a quote only within the customer's budget and the module policy."""

from decimal import Decimal
from enum import StrEnum

__all__ = ["QuoteRejected", "QuoteRejectionReason", "validate_budget"]


class QuoteRejectionReason(StrEnum):
    """Machine-readable reasons for rejecting a quote."""

    INVALID_BUDGET = "invalid_budget"
    BUDGET_EXCEEDED = "budget_exceeded"
    MODULE_LIMIT_EXCEEDED = "module_limit_exceeded"


class QuoteRejected(ValueError):
    """The requested quote violates a budget or acceptance limit."""

    def __init__(
        self, message: str, *, reason: QuoteRejectionReason | None = None
    ) -> None:
        super().__init__(message)
        self.reason = reason


def validate_budget(total: Decimal, budget: Decimal, limit: Decimal) -> None:
    if budget <= 0:
        raise QuoteRejected(
            "Budget must be positive",
            reason=QuoteRejectionReason.INVALID_BUDGET,
        )
    if total > budget:
        raise QuoteRejected(
            "Price exceeds the requested budget",
            reason=QuoteRejectionReason.BUDGET_EXCEEDED,
        )
    if total > limit:
        raise QuoteRejected(
            "Price exceeds the module limit",
            reason=QuoteRejectionReason.MODULE_LIMIT_EXCEEDED,
        )
