"""Calculate totals only for quantities accepted by the pricing policy."""

from typing import Final

from fastsprout.core import Decimal

__all__ = ["MIN_QUANTITY", "InvalidQuantity", "calculate_total"]

MIN_QUANTITY: Final = 1


class InvalidQuantity(ValueError):
    """The requested quantity is outside the provider's supported range."""


def calculate_total(
    quantity: int, unit_price: Decimal, maximum: int
) -> Decimal:
    if not MIN_QUANTITY <= quantity <= maximum:
        raise InvalidQuantity(
            f"Quantity must be between {MIN_QUANTITY} and {maximum}"
        )
    return unit_price * quantity
