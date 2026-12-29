"""Obtain an upstream price and apply the quote acceptance policy."""

from fastsprout.core import Context, Depends, uuid4
from fastsprout.interfaces.cli import cli
from service_a.facade import InvocationID, PriceRequestSchema, ServiceAFacade

from ..contracts.quote_schemas import Quote, QuoteRequestSchema
from ..domain.quote import validate_budget
from ..settings import ServiceBSettings

__all__ = ["prepare_quote"]

configuration: ServiceBSettings = Depends()
pricing_module_dependency: ServiceAFacade = Depends()
invocation_context: InvocationID = Context(lambda: InvocationID(str(uuid4())))


@cli
async def prepare_quote(
    request: QuoteRequestSchema,
    pricing_module: ServiceAFacade = pricing_module_dependency,
    settings: ServiceBSettings = configuration,
    invocation_id: InvocationID = invocation_context,
) -> Quote:
    price = await pricing_module.pricing.calculate(
        PriceRequestSchema(quantity=request.quantity)
    )
    validate_budget(price.total, request.budget, settings.max_total)
    return Quote(price=price, invocation_id=invocation_id)
