"""Check every action in a service with generated inputs."""

from fastsprout.actions import Service, action
from fastsprout.core import BaseSchema, Field
from fastsprout.testing.actions import BaseTestService


class PriceRequestSchema(BaseSchema):
    quantity: Field[int] = Field(ge=0, le=100)


class PriceSchema(BaseSchema):
    amount: int


class PricesService(Service):
    @action
    async def calculate(self, request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)


class TestPrices(BaseTestService[PricesService]):
    async def test_price_for_three_items(self, service: PricesService) -> None:
        result = await service.calculate(PriceRequestSchema(quantity=3))
        assert result == PriceSchema(amount=36)
