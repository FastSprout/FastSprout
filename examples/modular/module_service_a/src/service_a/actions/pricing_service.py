"""Apply the pricing policy using this module's configuration."""

from fastsprout.actions import action
from fastsprout.core import Context, Depends, uuid4
from fastsprout.interfaces.cli import cli

from ..contracts.invocation_schemas import InvocationID
from ..contracts.pricing_schemas import Price, PriceRequestSchema
from ..domain.pricing import calculate_total
from ..settings import ServiceASettings

__all__ = ["PricingService"]

configuration: ServiceASettings = Depends()
invocation_context: InvocationID = Context(lambda: InvocationID(str(uuid4())))


@cli
class PricingService:
    @action
    async def calculate(
        self,
        request: PriceRequestSchema,
        settings: ServiceASettings = configuration,
        invocation_id: InvocationID = invocation_context,
    ) -> Price:
        total = calculate_total(
            request.quantity, settings.unit_price, settings.max_quantity
        )
        return Price(
            quantity=request.quantity, total=total, invocation_id=invocation_id
        )
