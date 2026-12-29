"""Events exposed through the public facade."""

from typing import Self

from fastsprout.core import Decimal
from fastsprout.interfaces.events import Event

from .quote_schemas import Quote

__all__ = ["QuotePreparedEvent"]


class QuotePreparedEvent(Event):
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
