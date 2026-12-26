"""Quote requests and results exposed through the public facade."""

from fastsprout.core import Decimal, Schema, dataclass
from service_a.facade import InvocationID, Price

__all__ = ["Quote", "QuoteRequest"]


@dataclass(frozen=True, kw_only=True)
class QuoteRequest(Schema):
    quantity: int
    budget: Decimal


@dataclass(frozen=True, kw_only=True)
class Quote(Schema):
    price: Price
    invocation_id: InvocationID
