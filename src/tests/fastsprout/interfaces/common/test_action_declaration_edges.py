"""Preserve native class actions and Python classmethod descriptors."""

from functools import wraps

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import Action, action
from fastsprout.core import Depends, FastSproutError, Schema
from fastsprout.interfaces.common import (
    Binding,
    Operation,
    bindings,
    declare,
    declare_action,
    operation,
)
from fastsprout.interfaces.common.declaration import OperationBinding
from fastsprout.modular import Facade, Module
from fastsprout.modular.implementation.exposure import public_actions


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
    assert [
        item.value
        for item in exposed.bindings
        if isinstance(item, OperationBinding)
    ] == [Operation.QUERY]
    with pytest.raises(FastSproutError, match="activation is closed"):
        await read()
