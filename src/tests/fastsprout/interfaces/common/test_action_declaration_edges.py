"""Preserve native class actions and Python classmethod descriptors."""

from collections.abc import AsyncIterator
from functools import wraps
from inspect import signature

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import Action, action
from fastsprout.core import Depends, FastSproutError, Schema
from fastsprout.interfaces.common import (
    Binding,
    BoundAction,
    Operation,
    bindings,
    declare,
    declare_action,
    operation,
)
from fastsprout.interfaces.common.declaration import OperationBinding
from fastsprout.modular import Facade, Module
from fastsprout.modular.implementation.exposure import public_actions


def operations(item: BoundAction) -> list[Operation]:
    return [
        binding.value
        for binding in item.bindings
        if isinstance(binding, OperationBinding)
    ]


async def test_declaring_a_class_action_keeps_the_action_type() -> None:
    # given
    class Echo(Action[Schema, Schema]):
        async def __call__(self, value: Schema) -> Schema:
            return value

    binding = Binding()

    # when
    declared = declare_action(Echo, binding)
    value = Schema()
    result = await declared()(value)

    # then
    assert declared is Echo
    assert result is value
    assert list(bindings(declared)) == [binding]


def test_classmethod_can_wrap_a_callable_instance() -> None:
    # given
    class Name:
        def __call__(self, owner: type[object]) -> str:
            return owner.__name__

    class Group:
        name = classmethod(Name())

    # when
    declared = declare_action(Group, Binding())
    result = declared().name()

    # then
    assert result == "Group"


def test_shared_wrapped_source_keeps_explicit_repeated_bindings() -> None:
    # given
    binding = Binding()

    def original() -> None:
        pass

    declare(declare(original, binding), binding)

    @wraps(original)
    def wrapped() -> None:
        original()

    # when
    metadata = list(bindings(original, wrapped))

    # then
    assert metadata == [binding, binding]


async def test_stream_decorator_resolves_its_own_dependency() -> None:
    # given
    calls: list[str] = []

    def provide() -> int:
        calls.append("provide")
        return 2

    async def values(amount: int) -> AsyncIterator[int]:
        yield amount

    inner_binding = Binding()
    outer_binding = Binding()
    inner = declare_action(values, inner_binding)

    @wraps(inner)
    async def outer(
        amount: int, value: int = Depends(provide)
    ) -> AsyncIterator[int]:
        async for item in inner(amount):
            yield item + value

    # when
    declared = declare_action(outer, outer_binding)
    result = [value async for value in declared(5)]

    # then
    assert result == [7]
    assert calls == ["provide"]
    assert list(bindings(declared)) == [outer_binding, inner_binding]
    assert tuple(signature(declared).parameters) == ("amount",)


async def test_forwarding_stream_decorator_runs_before_dependencies() -> None:
    # given
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 2
        finally:
            events.append("close")

    async def values(value: int = Depends(resource)) -> AsyncIterator[int]:
        yield value

    inner = declare_action(values, Binding())

    @wraps(inner)
    async def outer() -> AsyncIterator[int]:
        events.append("decorator")
        async for item in inner():
            yield item

    # when
    declared = declare_action(outer, Binding())
    result = [value async for value in declared()]

    # then
    assert result == [2]
    assert events == ["decorator", "open", "close"]


async def test_inherited_stream_decorator_uses_module_settings() -> None:
    # given
    class Settings(BaseSettings):
        value: str = "default"

    def provide(settings: Settings = Depends()) -> str:
        return settings.value

    async def values(this: object) -> AsyncIterator[str]:
        yield "value"

    inner = declare_action(values, Binding())

    @wraps(inner)
    async def outer(
        this: object, value: str = Depends(provide)
    ) -> AsyncIterator[str]:
        async for item in inner(this):
            yield f"{item}:{value}"

    class Base:
        history = outer

    class Prices(Base):
        pass

    declare_action(Prices, Binding())

    class Catalog(Facade):
        prices: Prices = Prices()

    # when
    async with Module(Catalog, Settings(value="module")) as catalog:
        history = catalog.prices.history
        result = [value async for value in history()]

    # then
    assert result == ["value:module"]
    with pytest.raises(FastSproutError, match="activation is closed"):
        _ = [value async for value in history()]


@pytest.mark.parametrize("inherited", [False, True])
async def test_classmethod_action_keeps_dependencies_and_module_settings(
    inherited: bool,
) -> None:
    # given
    calls: list[str] = []

    class Settings(BaseSettings):
        value: str = "default"

    def check() -> None:
        calls.append("check")

    class Prices:
        @classmethod
        @operation(Operation.QUERY)
        @action(dependencies=[Depends(check)])
        async def read(cls, settings: Settings = Depends()) -> tuple[str, str]:
            return cls.__name__, settings.value

    declare_action(Prices, Binding())

    class RetailPrices(Prices):
        pass

    class Catalog(Facade):
        prices: Prices = RetailPrices() if inherited else Prices()

    # when
    async with Module(Catalog, Settings(value="module")) as catalog:
        read = catalog.prices.read
        result = await read()
        (exposed,) = public_actions(catalog, Catalog, None)

    # then
    assert result == ("RetailPrices" if inherited else "Prices", "module")
    assert calls == ["check"]
    assert operations(exposed) == [Operation.QUERY]
    with pytest.raises(FastSproutError, match="activation is closed"):
        await read()


@pytest.mark.parametrize("prepared", [False, True])
async def test_inherited_async_methods_use_module_settings(
    prepared: bool,
) -> None:
    # given
    class Settings(BaseSettings):
        value: str = "default"

    @operation(Operation.QUERY)
    async def read_price(this: object, settings: Settings = Depends()) -> str:
        return settings.value

    @operation(Operation.QUERY)
    async def price_history(
        this: object, settings: Settings = Depends()
    ) -> AsyncIterator[str]:
        yield settings.value

    class SharedPrices:
        read = read_price
        history = price_history

        @operation(Operation.QUERY)
        async def current(self, settings: Settings = Depends()) -> str:
            return settings.value

    if prepared:
        action(SharedPrices)

    class Prices(SharedPrices):
        pass

    declare_action(Prices, Binding())

    class Catalog(Facade):
        prices: Prices = Prices()

    # when
    async with Module(Catalog, Settings(value="module")) as catalog:
        read = catalog.prices.read
        history = catalog.prices.history
        value = await read()
        current = await catalog.prices.current()
        values = [item async for item in history()]
        exposed = tuple(public_actions(catalog, Catalog, None))

    # then
    assert value == current == "module"
    assert values == ["module"]
    assert {item.name for item in exposed} == {"read", "history", "current"}
    assert [operations(item) for item in exposed] == [[Operation.QUERY]] * 3
    with pytest.raises(FastSproutError, match="activation is closed"):
        await read()
    with pytest.raises(FastSproutError, match="activation is closed"):
        _ = [item async for item in history()]
