"""Individual actions follow Python method binding."""

from pathlib import Path
from types import ModuleType

import pytest

from fastsprout.actions import FunctionAction, action
from fastsprout.core import Depends
from tests.type_checking import TypeChecker


def test_receiver_action_typing(type_checker: TypeChecker) -> None:
    type_checker.check(
        Path(__file__).with_name("receiver_action_typing.py.txt")
    )


@pytest.mark.parametrize("grouped", [False, True])
async def test_action_method_binds_any_receiver_name(grouped: bool) -> None:
    calls: list[str] = []

    def check() -> None:
        calls.append("check")

    module = ModuleType("receiver_example")
    module.__dict__.update(action=action, check=check, Depends=Depends)
    exec(
        "class Catalog:\n"
        "    prefix = 'hello '\n"
        "    @action(dependencies=[Depends(check)])\n"
        "    async def greet(this, name: str) -> str:\n"
        "        return this.prefix + name\n",
        module.__dict__,
    )
    catalog_type = module.Catalog

    if grouped:
        action(catalog_type)

    catalog = catalog_type()
    assert await catalog.greet("world") == "hello world"
    assert await catalog_type.greet(catalog, "there") == "hello there"
    assert await catalog_type.greet(this=catalog, name="again") == "hello again"
    assert calls == ["check", "check", "check"]


@pytest.mark.parametrize("grouped", [False, True])
async def test_action_fields_and_static_methods_stay_unbound(
    grouped: bool,
) -> None:
    @action
    async def lookup(value: str) -> str:
        return value

    assert isinstance(lookup, FunctionAction)

    class Catalog:
        read = lookup

        @staticmethod
        @action
        async def first(value: str) -> str:
            return value

        @action
        @staticmethod
        async def second(value: str) -> str:
            return value

    if grouped:
        action(Catalog)

    catalog = Catalog()
    assert await catalog.read("field") == "field"
    assert await catalog.first("first") == "first"
    assert await catalog.second("second") == "second"


@pytest.mark.parametrize("explicit", [False, True])
async def test_group_binds_action_assigned_after_class_creation(
    explicit: bool,
) -> None:
    # given
    class Catalog:
        async def greet(self, name: str) -> str:
            return f"hello {name}"

    name = "greet"
    wrapped = (
        FunctionAction(Catalog.greet) if explicit else action(Catalog.greet)
    )
    setattr(Catalog, name, wrapped)

    # when
    action(Catalog)
    result = await Catalog().greet("world")

    # then
    assert result == "hello world"
