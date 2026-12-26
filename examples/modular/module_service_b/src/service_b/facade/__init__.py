"""Explicit public exports for module consumers."""

from typing import Protocol

from fastsprout.modular import Facade
from service_a.facade import InvalidQuantity, InvocationID

from ..contracts.events import QuotePreparedEvent
from ..contracts.quote_schemas import Quote, QuoteRequest
from ..domain.quote import QuoteRejected, QuoteRejectionReason
from ..settings import ServiceBSettings

__all__ = [
    "InvalidQuantity",
    "InvocationID",
    "PrepareQuoteable",
    "Quote",
    "QuotePreparedEvent",
    "QuoteRejected",
    "QuoteRejectionReason",
    "QuoteRequest",
    "ServiceBFacade",
    "ServiceBSettings",
]


class PrepareQuoteable(Protocol):
    async def __call__(self, request: QuoteRequest) -> Quote: ...


class ServiceBFacade(Facade):
    """Public API of ServiceB.

    Import QuoteRequest, Quote, QuoteRejected, InvalidQuantity, InvocationID
    and ServiceBSettings from service_b.facade.
    """

    prepare_quote: PrepareQuoteable
