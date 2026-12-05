"""Pricing uses the module's settings and preserves the invocation identity."""

from decimal import Decimal

import pytest
from fastsprout.actions import action
from fastsprout.core import Context, FastSproutError
from fastsprout.modular import Module

from service_a.facade import (
    InvalidQuantity,
    InvocationID,
    Price,
    PriceRequest,
    ServiceASettings,
)
from service_a.module import module


@action
async def calculate_price(
    quantity: int,
    invocation_id: InvocationID = Context(lambda: InvocationID("pricing")),
) -> Price:
    settings = ServiceASettings(unit_price=Decimal("7.25"), max_quantity=5)
    request = PriceRequest(quantity=quantity)
    async with Module(
        module.facade, settings, configure=module.configure
    ) as facade:
        calculate = facade.pricing.calculate
        price = await calculate(request)

    assert price.invocation_id is invocation_id
    with pytest.raises(FastSproutError, match="Module activation is closed"):
        await calculate(request)
    return price


async def test_price() -> None:
    price = await calculate_price(3)

    assert price.total == Decimal("21.75")
    assert price.quantity == 3


@pytest.mark.parametrize("quantity", [0, -1, 6])
async def test_rejected_quantity(quantity: int) -> None:
    with pytest.raises(InvalidQuantity, match="between 1 and 5"):
        await calculate_price(quantity)
