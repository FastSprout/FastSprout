"""Reject dataclass actions at module activation."""

from dataclasses import make_dataclass

import pytest

from fastsprout.actions import Action, action
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.modular import Facade, Module

PRIVATE_SERVICE = "_prices"


@pytest.mark.parametrize("group", [False, True])
async def test_module_rejects_dataclass_action(group: bool) -> None:
    # given
    @action
    class PricesService:
        pass

    class PriceAction(Action[BaseSchema, BaseSchema]):
        async def __call__(self, value: BaseSchema) -> BaseSchema:
            return value

    action_type = PricesService if group else PriceAction
    data_action = make_dataclass("DataAction", [], bases=(action_type,))()

    class Catalog(Facade):
        prices: object

        def __init__(self) -> None:
            self.prices = data_action

    # when
    with pytest.raises(
        FastSproutError, match="cannot be dataclasses"
    ) as caught:
        async with Module(Catalog):
            pytest.fail("A dataclass action was activated")

    # then
    assert isinstance(caught.value, TypeError)


async def test_module_rejects_private_dataclass_service() -> None:
    # given
    @action
    class PricesService:
        pass

    data_service = make_dataclass("DataService", [], bases=(PricesService,))()

    class Catalog:
        def __init__(self) -> None:
            setattr(self, PRIVATE_SERVICE, data_service)

        @classmethod
        def __help__(cls) -> str:
            return "Catalog"

    # when
    with pytest.raises(
        FastSproutError, match="cannot be dataclasses"
    ) as caught:
        async with Module(Catalog):
            pytest.fail("A dataclass service was activated")

    # then
    assert isinstance(caught.value, TypeError)
