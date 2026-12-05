"""Explicit public exports for module consumers."""

from typing import Protocol

from fastsprout.core import Depends
from fastsprout.modular import Facade

from ..contracts.invocation import InvocationID
from ..contracts.pricing import Price, PriceRequest
from ..domain.pricing import MIN_QUANTITY, InvalidQuantity, calculate_total
from ..settings import ServiceASettings

__all__ = [
    "MIN_QUANTITY",
    "InvalidQuantity",
    "InvocationID",
    "Price",
    "PriceRequest",
    "Pricingable",
    "ServiceAFacade",
    "ServiceASettings",
    "calculate_total",
]


class Pricingable(Protocol):
    """Public operations of the pricing group."""

    async def calculate(self, request: PriceRequest) -> Price: ...


class ServiceAFacade(Facade):
    """Public API of ServiceA.

    Import PriceRequest, Price, InvalidQuantity, InvocationID and
    ServiceASettings from service_a.facade.
    """

    pricing: Pricingable

    def __init__(self, pricing: Pricingable = Depends()) -> None:
        self.pricing = pricing
