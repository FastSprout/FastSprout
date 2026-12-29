"""Share one pricing action between NiceGUI and a native gRPC listener."""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, PositiveInt
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.grpc import GRPC, grpc
from fastsprout.interfaces.web import Web, web
from fastsprout.modular import BaseSettings, Module


class PricingSettings(BaseSettings):
    unit_price: PositiveInt = 12


class OrderSchema(BaseSchema):
    quantity: PositiveInt


class PriceSchema(BaseSchema):
    total: int


@web
@grpc
async def quote(
    request: OrderSchema, settings: PricingSettings = Depends()
) -> PriceSchema:
    """Calculate the total in EUR."""
    return PriceSchema(total=request.quantity * settings.unit_price)


network = Network(Web(), GRPC())
boot = Boot(
    network, modules=(Module.from_namespace(__name__, PricingSettings()),)
)
