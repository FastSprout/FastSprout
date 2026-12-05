"""Quote requests and results exposed through the public facade."""

from decimal import Decimal
from typing import Self

from fastsprout.core import Schema, dataclass
from fastsprout.events import Event
from service_a.facade import InvocationID, Price

__all__ = ["Quote", "QuotePrepared", "QuoteRequest"]


@dataclass(frozen=True, kw_only=True)
class QuoteRequest(Schema):
    quantity: int
    budget: Decimal


@dataclass(frozen=True, kw_only=True)
class Quote(Schema):
    price: Price
    invocation_id: InvocationID


class QuotePrepared(Event):
    """An accepted quote available for downstream processing."""

    quantity: int
    total: Decimal
    invocation_id: str

    @classmethod
    def from_quote(cls, quote: Quote) -> Self:
        return cls(
            quantity=quote.price.quantity,
            total=quote.price.total,
            invocation_id=quote.invocation_id,
        )
