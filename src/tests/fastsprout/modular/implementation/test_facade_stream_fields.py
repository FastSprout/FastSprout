"""Standalone stream actions exposed by a facade retain their module."""

from collections.abc import AsyncIterator, Callable
from functools import wraps
from inspect import getattr_static, signature

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
from fastsprout.interfaces.common import (
    Binding,
    bindings,
    declare,
    declare_action,
)
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    value: str = "default"


async def test_facade_stream_field_keeps_its_module_and_lifetime() -> None:
    # given
    closed: list[str] = []

    async def values(settings: Settings = Depends()) -> AsyncIterator[str]:
        try:
            yield settings.value
            yield settings.value
        finally:
            closed.append(settings.value)

    stream = declare_action(values, Binding())

    class Catalog(Facade):
        rows: Callable[[], AsyncIterator[str]] = stream

    class Archive(Facade):
        rows: Callable[[], AsyncIterator[str]] = stream

    # when
    async with (
        Module(Catalog, Settings(value="catalog")) as catalog,
        Module(Archive, Settings(value="archive")) as archive,
    ):
        saved = catalog.rows
        suspended = saved()
        first = await anext(suspended)
        other = [item async for item in archive.rows()]

    # then
    assert first == "catalog"
    assert other == ["archive", "archive"]
    assert sorted(closed) == ["archive", "catalog"]
    with pytest.raises(FastSproutError, match="closed"):
        await anext(saved())


async def test_standalone_stream_can_be_called_without_a_module() -> None:
    # given
    async def values(settings: Settings = Depends()) -> AsyncIterator[str]:
        yield settings.value

    stream = declare_action(values, Binding())

    class Base(Facade):
        rows: Callable[[], AsyncIterator[str]] = stream

    class Catalog(Base):
        pass

    # when
    catalog = Catalog()
    result = [item async for item in catalog.rows()]
    async with Module(Catalog, Settings(value="owned")) as active:
        inherited = [item async for item in active.rows()]

    # then
    assert result == ["default"]
    assert inherited == ["owned"]
    assert signature(catalog.rows) == signature(values)


async def test_structural_facade_exposes_a_standalone_stream() -> None:
    # given
    async def values(settings: Settings = Depends()) -> AsyncIterator[str]:
        yield settings.value

    stream = declare_action(values, Binding())

    class Catalog:
        rows: Callable[[], AsyncIterator[str]] = stream

        @classmethod
        def __help__(cls) -> str:
            return "Catalog"

    # when
    async with Module(Catalog, Settings(value="owned")) as catalog:
        saved = catalog.rows
        result = [item async for item in saved()]

    # then
    assert result == ["owned"]
    with pytest.raises(FastSproutError, match="closed"):
        await anext(saved())


async def test_stream_field_preserves_repeated_declarations() -> None:
    # given
    first, repeated = Binding(), Binding()

    async def values() -> AsyncIterator[int]:
        yield 1

    original = declare_action(values, first)

    @wraps(original)
    async def wrapper() -> AsyncIterator[int]:
        async for value in original():
            yield value

    stream = declare_action(wrapper, repeated)
    stream = declare(stream, repeated)
    expected = tuple(bindings(stream))

    class Catalog(Facade):
        rows: Callable[[], AsyncIterator[int]] = stream

    # when
    actual = tuple(bindings(getattr_static(Catalog, "rows")))
    async with Module(Catalog) as catalog:
        result = [item async for item in catalog.rows()]

    # then
    assert expected == (repeated, repeated, first)
    assert actual == expected
    assert result == [1]


@pytest.mark.parametrize("annotated", [False, True])
async def test_facade_stream_cannot_be_exposed_by_another_module(
    annotated: bool,
) -> None:
    # given
    async def values() -> AsyncIterator[int]:
        yield 1

    stream = declare_action(values, Binding())

    class Catalog(Facade):
        rows: Callable[[], AsyncIterator[int]] = stream

    # when
    async with Module(Catalog) as catalog:
        saved = catalog.rows

        class Annotated(Facade):
            rows: Callable[[], AsyncIterator[int]] = saved

        class Inferred(Facade):
            rows = saved

        # then
        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Annotated if annotated else Inferred):
                pass
        assert [item async for item in saved()] == [1]


def test_facade_stream_preparation_preserves_subclass_keywords() -> None:
    # given
    class Tagged:
        tag: str

        def __init_subclass__(cls, *, tag: str, **kwargs: object) -> None:
            super().__init_subclass__(**kwargs)
            cls.tag = tag

    # when
    class Catalog(Facade, Tagged, tag="catalog"):
        pass

    # then
    assert Catalog.tag == "catalog"


async def test_facade_stream_keeps_decorator_and_dependency_order() -> None:
    # given
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    async def values(value: int = Depends(resource)) -> AsyncIterator[int]:
        yield value

    original = declare_action(values, Binding())

    @wraps(original)
    async def wrapper() -> AsyncIterator[int]:
        events.append("decorator")
        async for item in original():
            yield item

    stream = declare_action(wrapper, Binding())

    class Catalog(Facade):
        rows: Callable[[], AsyncIterator[int]] = stream

    # when
    async with Module(Catalog) as catalog:
        result = [item async for item in catalog.rows()]

    # then
    assert result == [3]
    assert events == ["decorator", "open", "close"]


def expose(
    target: Callable[..., AsyncIterator[str]],
) -> Callable[..., AsyncIterator[str]]:
    @wraps(target)
    async def wrapper(*args: object, **kwargs: object) -> AsyncIterator[str]:
        async for item in target(*args, **kwargs):
            yield item

    return declare_action(wrapper, Binding())


async def test_facade_stream_method_remains_forbidden_through_a_decorator() -> (
    None
):
    # given
    class Catalog(Facade):
        @expose
        async def rows(self) -> AsyncIterator[str]:
            yield "invalid"

    # when
    with pytest.raises(FastSproutError) as error:
        async with Module(Catalog):
            pass

    # then
    assert "Catalog.rows implements a facade action" in str(error.value)


def test_facade_stream_preparation_ignores_unrelated_members() -> None:
    # given
    class Data:
        @property
        def __wrapped__(self) -> object:
            pytest.fail("Ordinary facade data was inspected as a wrapper")

    async def values() -> AsyncIterator[int]:
        yield 1

    data = Data()
    vars(values)["__wrapped__"] = values

    # when
    class Catalog(Facade):
        value = data
        rows = values

    # then
    assert Catalog.value is data
    assert getattr_static(Catalog, "rows") is values


async def test_late_static_group_stream_keeps_its_interface_binding() -> None:
    # given
    @action
    class GroupService:
        pass

    async def values() -> AsyncIterator[int]:
        yield 1

    binding = Binding()
    stream = declare_action(values, binding)
    type.__setattr__(GroupService, "rows", staticmethod(stream))
    declare_action(GroupService, Binding())

    # when
    declared = tuple(bindings(vars(GroupService)["rows"]))

    # then
    assert declared == (binding,)
