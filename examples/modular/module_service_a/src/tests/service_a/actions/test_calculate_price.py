"""Pricing uses the module's settings and preserves the invocation identity."""

from fastsprout.actions import action
from fastsprout.core import Context, Decimal, FastSproutError, inject_depends
from fastsprout.modular import Module
from fastsprout.testing.core import pytest

from service_a.facade import (
    InvalidQuantity,
    InvocationID,
    Price,
    PriceRequestSchema,
    ServiceASettings,
)
from service_a.module import module


@inject_depends
async def calculate_price(
    quantity: int,
    invocation_id: InvocationID = Context(lambda: InvocationID("pricing")),
) -> Price:
    settings = ServiceASettings(unit_price=Decimal("7.25"), max_quantity=5)
    request = PriceRequestSchema(quantity=quantity)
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


async def test_declared_module_loads_settings_at_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setenv("SERVICE_A_UNIT_PRICE", "6.50")

    @action
    async def run(
        invocation_id: InvocationID = Context(lambda: InvocationID("env")),
    ) -> Price:
        async with module as facade:
            price = await facade.pricing.calculate(
                PriceRequestSchema(quantity=3)
            )
        assert price.invocation_id is invocation_id
        return price

    # when
    price = await run()

    # then
    assert price.total == Decimal("19.50")


@pytest.mark.parametrize("quantity", [0, -1, 6])
async def test_rejected_quantity(quantity: int) -> None:
    with pytest.raises(InvalidQuantity, match="between 1 and 5"):
        await calculate_price(quantity)
