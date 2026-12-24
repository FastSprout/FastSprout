"""Check actions in nested services without an interface adapter."""

from fastsprout.actions import Service, action
from fastsprout.core import BaseSchema, Depends, Field
from fastsprout.testing.actions import BaseTestService


class PriceRequestSchema(BaseSchema):
    quantity: Field[int] = Field(ge=0, le=100)


class PriceSchema(BaseSchema):
    amount: int


class PricesService(Service):
    @action
    async def calculate(self, request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)


class CatalogService(Service):
    prices: PricesService = Depends()


class TestCatalog(BaseTestService[CatalogService]): ...
