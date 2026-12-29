"""Explicit public exports for module consumers."""

from typing import Protocol

from fastsprout.modular import Facade

from ..contracts.invocation_schemas import InvocationID
from ..contracts.pricing_schemas import Price, PriceRequestSchema
from ..domain.pricing import MIN_QUANTITY, InvalidQuantity, calculate_total
from ..settings import ServiceASettings

__all__ = [
    "MIN_QUANTITY",
    "InvalidQuantity",
    "InvocationID",
    "Price",
    "PriceRequestSchema",
    "Pricingable",
    "ServiceAFacade",
    "ServiceASettings",
    "calculate_total",
]


class Pricingable(Protocol):
    """Public operations of the pricing group."""

    async def calculate(self, request: PriceRequestSchema) -> Price: ...


class ServiceAFacade(Facade):
    """Public API of ServiceA.

    Import PriceRequestSchema, Price, InvalidQuantity, InvocationID and
    ServiceASettings from service_a.facade.
    """

    pricing: Pricingable
