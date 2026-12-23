"""Boot supplies an interface with the actions owned by selected modules."""

from collections.abc import Awaitable, Callable, Iterable
from functools import wraps

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.actions.action import FunctionAction
from fastsprout.boot import Boot
from fastsprout.boot.implementation import ModuleSelection
from fastsprout.core import Depends, FastSproutError
from fastsprout.interfaces.common import BoundAction, Operation, operation
from fastsprout.interfaces.common.implementation.contract import action_contract
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    label: str = "default"


@action
class PricesService:
    @action
    async def calculate(self, settings: Settings = Depends()) -> str:
        return settings.label


@action
async def catalog_name(settings: Settings = Depends()) -> str:
    return settings.label


class Catalog(Facade):
    prices: PricesService
    name = catalog_name


class Capture(ModuleSelection):
    def __init__(self) -> None:
        super().__init__()
        self.actions: list[BoundAction] = []
        self.values: list[str] = []

    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        for item in actions:
            self.actions.append(item)
            assert isinstance(item.action, FunctionAction)
            self.values.append(await item.action())


async def test_boot_exposes_module_group_with_its_settings() -> None:
    # given
    adapter = Capture()
    adapter.include(Module(Catalog, Settings(label="catalog")))

    # when
    await Boot(adapter).run()

    # then
    assert adapter.values == ["catalog", "catalog"]
    assert {item.name for item in adapter.actions} == {"calculate", "name"}
    prices = next(item for item in adapter.actions if item.name == "calculate")
    assert prices.groups[0].name == "PricesService"


async def test_two_interfaces_share_one_module_activation() -> None:
    # given
    module = Module(Catalog, Settings(label="catalog"))
    first, second = Capture(), Capture()
    first.include(module)
    second.include(module)

    # when
    await Boot(first, second).run()

    # then
    assert first.values == second.values == ["catalog", "catalog"]
    groups = [
        next(item.groups[0] for item in adapter.actions if item.groups)
        for adapter in (first, second)
    ]
    assert groups[0].identity == groups[1].identity


async def test_boot_loads_module_settings_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    module = Module(Catalog, Settings)
    first, second = Capture(), Capture()
    first.include(module)
    second.include(module)
    monkeypatch.setenv("LABEL", "boot")

    # when
    await Boot(first, second).run()

    # then
    assert first.values == second.values == ["boot", "boot"]


async def test_external_server_keeps_actions_active_until_shutdown() -> None:
    # given
    adapter = Capture()
    adapter.include(Module(Catalog, Settings(label="catalog")))
    boot = Boot(adapter)

    # when
    async with boot.action_scope(adapter) as actions:
        price = next(
            item.action for item in actions if item.name == "calculate"
        )
        assert isinstance(price, FunctionAction)
        result = await price()

    # then
    assert result == "catalog"
    with pytest.raises(FastSproutError, match="activation is closed"):
        await price()


async def test_external_server_requires_its_own_adapter() -> None:
    # given
    adapter = Capture()
    boot = Boot(adapter)

    # when
    other = Capture()

    # then
    with pytest.raises(FastSproutError, match="own Boot"):
        async with boot.action_scope(other):
            pass


async def test_public_typed_property_is_exposed() -> None:
    # given
    class Public(Facade):
        def __init__(self) -> None:
            self.storage = PricesService()

        @property
        def prices(self) -> PricesService:
            return self.storage

    adapter = Capture()
    adapter.include(Module(Public, Settings(label="property")))

    # when
    await Boot(adapter).run()

    # then
    assert adapter.values == ["property"]


async def test_cyclic_group_is_rejected() -> None:
    # given
    @action
    class LoopService:
        child: "LoopService"

        def __init__(self) -> None:
            self.child = self

    class Public(Facade):
        loop: LoopService

    adapter = Capture()
    adapter.include(Module(Public))
    boot = Boot(adapter)

    # when
    scope = boot.action_scope(adapter)

    # then
    with pytest.raises(FastSproutError, match="Cyclic public action group"):
        async with scope:
            pass


async def test_common_contract_describes_delivered_actions() -> None:
    # given
    @operation(Operation.QUERY)
    @action
    class PricingService:
        @action
        async def calculate(
            self, quantity: int, settings: Settings = Depends()
        ) -> str:
            return f"{settings.label}:{quantity}"

    class Public(Facade):
        pricing: PricingService

    class Inspecting(Capture):
        async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
            for item in actions:
                contract = action_contract(item)
                self.actions.append(item)
                assert contract.hierarchy == ("pricing",)
                assert contract.operation is Operation.QUERY
                assert tuple(contract.signature.parameters) == ("quantity",)
                assert contract.key is contract.signature.parameters["quantity"]
                assert isinstance(item.action, FunctionAction)
                value = await item.action(3)
                assert isinstance(value, str)
                self.values.append(value)

    adapter = Inspecting()
    adapter.include(Module(Public, Settings(label="catalog")))

    # when
    await Boot(adapter).run()

    # then
    assert adapter.values == ["catalog:3"]


async def test_boot_exposes_a_wrapped_callable_action() -> None:
    class Calculator:
        async def __call__(self, value: int) -> int:
            return value * 2

    calculator = Calculator()

    @action
    @wraps(calculator)
    async def calculate(value: int) -> int:
        return await calculator(value)

    class Public(Facade):
        price: Callable[[int], Awaitable[int]] = calculate

    class Inspecting(Capture):
        async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
            for item in actions:
                contract = action_contract(item)
                assert contract.signature.parameters["value"].annotation is int
                assert contract.signature.return_annotation is int
                assert isinstance(item.action, FunctionAction)
                assert await item.action(6) == 12
                self.actions.append(item)

    adapter = Inspecting()
    adapter.include(Module(Public))
    await Boot(adapter).run()
    assert len(adapter.actions) == 1
