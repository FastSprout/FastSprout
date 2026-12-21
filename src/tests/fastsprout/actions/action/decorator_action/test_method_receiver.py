"""Individual actions follow Python method binding."""

from pathlib import Path
from types import ModuleType

import pytest

from fastsprout.actions import FunctionAction, action
from fastsprout.core import Depends, inject_depends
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


async def test_method_dependency_overrides_follow_service_inheritance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    calls: list[str] = []

    async def base_override() -> None:
        calls.append("base")

    async def child_override() -> None:
        calls.append("child")

    class PricesService:
        @action
        async def authorize(self) -> None:
            calls.append("original")

        @action
        async def price(self, auth: None = Depends(authorize)) -> None:
            pass

    class SaleService(PricesService):
        pass

    monkeypatch.setitem(
        inject_depends.dependency_overrides,
        PricesService.authorize,
        base_override,
    )

    # when
    await SaleService().price()
    monkeypatch.setitem(
        inject_depends.dependency_overrides,
        SaleService.authorize,
        child_override,
    )
    await SaleService().price()
    await PricesService().price()

    # then
    assert calls == ["base", "child", "base"]


class StaticPricesService:
    @staticmethod
    @action
    async def first() -> None:
        raise AssertionError("Expected an override")

    @action
    @staticmethod
    async def second() -> None:
        raise AssertionError("Expected an override")

    @action
    async def price(
        self, first: None = Depends(first), second: None = Depends(second)
    ) -> None:
        pass


async def test_static_action_dependency_accepts_class_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    calls: list[str] = []

    async def first_override() -> None:
        calls.append("first")

    async def second_override() -> None:
        calls.append("second")

    monkeypatch.setitem(
        inject_depends.dependency_overrides,
        StaticPricesService.first,
        first_override,
    )
    monkeypatch.setitem(
        inject_depends.dependency_overrides,
        StaticPricesService.second,
        second_override,
    )

    # when
    await StaticPricesService().price()

    # then
    assert calls == ["first", "second"]


async def test_aliased_method_dependency_accepts_class_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    calls: list[str] = []

    async def override() -> None:
        calls.append("override")

    class PricesService:
        @action
        async def original(self) -> None:
            calls.append("original")

        alias = original

        @action
        async def price(self, auth: None = Depends(original)) -> None:
            pass

        del original

    monkeypatch.setitem(
        inject_depends.dependency_overrides, PricesService.alias, override
    )

    # when
    await PricesService().price()

    # then
    assert calls == ["override"]
