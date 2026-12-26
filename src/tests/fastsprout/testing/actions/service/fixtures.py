"""Services and schemas used by contract tests."""

from fastsprout.actions import Service, action
from fastsprout.core import BaseSchema, Depends, Field


class PriceRequestSchema(BaseSchema):
    quantity: Field[int] = Field(ge=3, le=10)


class PriceSchema(BaseSchema):
    amount: int


def rate() -> int:
    return 12


class PricesService(Service):
    @action
    async def calculate(
        self, request: PriceRequestSchema, multiplier: int = Depends(rate)
    ) -> PriceSchema:
        assert 3 <= request.quantity <= 10
        return PriceSchema(amount=request.quantity * multiplier)

    @action
    async def default(self) -> PriceSchema:
        return PriceSchema(amount=12)

    @action
    async def positional(self, request: PriceRequestSchema, /) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)

    @classmethod
    @action
    async def from_class(cls, request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)
