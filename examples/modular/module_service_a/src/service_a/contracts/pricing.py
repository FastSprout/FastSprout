"""Pricing inputs and results shared through the public facade."""

from decimal import Decimal

from fastsprout.core import Schema, dataclass

from .invocation import InvocationID

__all__ = ["Price", "PriceRequest"]


@dataclass(frozen=True, kw_only=True)
class PriceRequest(Schema):
    quantity: int


@dataclass(frozen=True, kw_only=True)
class Price(Schema):
    quantity: int
    total: Decimal
    invocation_id: InvocationID
