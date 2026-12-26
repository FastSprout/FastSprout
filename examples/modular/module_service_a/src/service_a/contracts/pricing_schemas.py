"""Pricing inputs and results shared through the public facade."""

from fastsprout.core import Decimal, Schema, dataclass

from .invocation_schemas import InvocationID

__all__ = ["Price", "PriceRequest"]


@dataclass(frozen=True, kw_only=True)
class PriceRequest(Schema):
    quantity: int


@dataclass(frozen=True, kw_only=True)
class Price(Schema):
    quantity: int
    total: Decimal
    invocation_id: InvocationID
