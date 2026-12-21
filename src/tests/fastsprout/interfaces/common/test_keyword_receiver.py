"""Module settings for group methods called with a named receiver."""

import asyncio
import builtins
from collections.abc import AsyncIterator, Iterator
from contextvars import Context
from functools import lru_cache
from typing import Protocol, runtime_checkable

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.interfaces.common import Binding, declare_action
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    value: str = "default"


class Prices:
    def read(this, settings: Settings = Depends()) -> str:  # noqa: N805
        return settings.value

    def values(this, settings: Settings = Depends()) -> Iterator[str]:  # noqa: N805
        yield settings.value


declare_action(Prices, Binding())


class Catalog(Facade):
    prices: Prices


async def test_named_receiver_uses_its_module_settings() -> None:
    async with Module(Catalog, Settings(value="owned")) as catalog:
        assert Prices.read(this=catalog.prices) == "owned"


async def test_named_receiver_preserves_settings_during_iteration() -> None:
    async with Module(Catalog, Settings(value="owned")) as catalog:
        assert list(Prices.values(this=catalog.prices)) == ["owned"]


async def test_local_receiver_annotation_preserves_module_settings() -> None:
    class LocalPrices:
        async def label(
            this: "LocalPrices",  # noqa: N805
            settings: Settings = Depends(),
        ) -> str:
            return settings.value

    declare_action(LocalPrices, Binding())

    class LocalCatalog(Facade):
        prices: LocalPrices

    async with Module(LocalCatalog, Settings(value="owned")) as catalog:
        assert await catalog.prices.label() == "owned"


@pytest.mark.parametrize("explicit", [False, True])
async def test_cached_method_keeps_its_module_settings(explicit: bool) -> None:
    # given
    calls: list[str] = []

    def label(settings: Settings = Depends()) -> str:
        return settings.value

    class Labels:
        @lru_cache(maxsize=1)  # noqa: B019 - scoped test class and instance.
        def read(this, value: str = Depends(label)) -> str:  # noqa: N805 - exercise a valid receiver name.
            calls.append(value)
            return value

        def values(this, value: str = Depends(label)) -> Iterator[str]:  # noqa: N805 - exercise a valid receiver name.
            yield value

        if explicit:
            read = declare_action(read, Binding())
            values = declare_action(values, Binding())

    declare_action(Labels, Binding())

    class Public(Facade):
        labels: Labels

    # when
    async with Module(Public, Settings(value="owned")) as public:
        results = public.labels.read(), public.labels.read()
        values = list(Labels.values(this=public.labels))

    # then
    assert results == ("owned", "owned")
    assert values == ["owned"]
    assert calls == ["owned"]


def test_reused_generator_keeps_its_receiver() -> None:
    # given
    class Source:
        def list(this: object) -> Iterator[builtins.list[int]]:  # noqa: N805  # Python allows receiver names other than self.
            yield [4]

    class Group:
        list = Source.list

    # when
    declare_action(Group, Binding())
    result = list(Group().list())

    # then
    assert result == [[4]]


@runtime_checkable
class ReceiverGroupable(Protocol):
    def sync(self) -> str: ...

    async def asynchronous(self) -> str: ...

    async def decorated(self) -> str: ...

    async def static(self) -> str: ...

    async def decorated_static(self) -> str: ...

    def stream(self) -> AsyncIterator[str]: ...

    def static_stream(self) -> AsyncIterator[str]: ...


@pytest.mark.parametrize("native_group", [False, True])
async def test_group_methods_use_module_settings_with_any_receiver_name(
    native_group: bool,
) -> None:
    # given
    # Define a legal receiver name that the style linter would otherwise reject.
    namespace: dict[str, object] = {}
    exec(
        "class Group:\n"
        "    def sync(this, settings: Settings = Depends()) -> str:\n"
        "        return settings.value\n"
        "    async def asynchronous(this: object, settings: Settings = Depends()) -> str:\n"
        "        return settings.value\n"
        "    @action\n"
        "    async def decorated(this, settings: Settings = Depends()) -> str:\n"
        "        return settings.value\n"
        "    @staticmethod\n"
        "    async def static(settings: Settings = Depends()) -> str:\n"
        "        return settings.value\n"
        "    @staticmethod\n"
        "    @action\n"
        "    async def decorated_static(settings: Settings = Depends()) -> str:\n"
        "        return settings.value\n"
        "    async def stream(this, settings: Settings = Depends()):\n"
        "        yield settings.value\n"
        "    @staticmethod\n"
        "    async def static_stream(settings: Settings = Depends()):\n"
        "        yield settings.value\n",
        globals(),
        namespace,
    )
    group = namespace["Group"]
    assert isinstance(group, type)
    if native_group:
        group = action(group)
    declare_action(group, Binding())
    instance: object = group()
    assert isinstance(instance, ReceiverGroupable)

    class Public(Facade):
        group: ReceiverGroupable = instance

    async def collect(values: AsyncIterator[str]) -> list[str]:
        return [item async for item in values]

    # when
    async with Module(Public, Settings(value="module")) as public:
        sync = Context().run(public.group.sync)
        calls = (
            public.group.asynchronous(),
            public.group.decorated(),
            public.group.static(),
            public.group.decorated_static(),
            collect(public.group.stream()),
            collect(public.group.static_stream()),
        )
        async_results = await asyncio.gather(
            *(asyncio.create_task(call, context=Context()) for call in calls)
        )

    # then
    assert sync == "module"
    assert async_results == ["module"] * 4 + [["module"], ["module"]]
