"""Provide domain-specific input to an automatically tested action."""

from typing import Mapping

from fastsprout.actions import Service, action
from fastsprout.core import BaseSchema
from fastsprout.testing.actions import BaseTestService
from fastsprout.testing.core import pytest


class PriceRequestSchema(BaseSchema):
    quantity: int


class PriceSchema(BaseSchema):
    amount: int


class PricesService(Service):
    @action
    async def calculate(self, request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)


class TestPrices(BaseTestService[PricesService]):
    @pytest.fixture
    def action_inputs(self) -> Mapping[str, Mapping[str, object]]:
        return {"calculate": {"request": PriceRequestSchema(quantity=3)}}
