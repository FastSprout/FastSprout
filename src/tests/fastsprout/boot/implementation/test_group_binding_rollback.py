"""A failed Boot startup does not leave unrelated groups bound."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot.implementation import Boot, ModuleSelection
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.core.depends.providers import ModuleProvider
from fastsprout.modular import Facade, Module
from fastsprout.modular.implementation.activation import open_facade


class Settings(BaseSettings):
    value: int = 0


@action
async def read_value(settings: Settings = Depends()) -> int:
    return settings.value


class Contract:
    value: Callable[[], Awaitable[int]]

    def __init__(self) -> None:
        self.value = read_value

    @classmethod
    def __help__(cls) -> str:
        return "Contract"


@action
class GroupService:
    @action
    async def read(self, settings: Settings = Depends()) -> int:
        return settings.value


class Source(Facade):
    group: GroupService

    def __init__(self) -> None:
        self.group = GroupService()


class Adapter(ModuleSelection):
    started = False

    async def __call__(self, host: Hostable) -> None:
        self.started = True


async def test_failed_startup_releases_only_new_group_ownership() -> None:
    # given
    source = Source()
    fresh = GroupService()

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[Source] = lambda: source

    class Broken(Facade):
        first: GroupService = fresh
        second: GroupService = source.group

    class Valid(Facade):
        group: GroupService = fresh

    adapter = Adapter()
    adapter.include(Module(Source, Settings(value=7), configure=configure))
    adapter.include(Module(Broken))

    # when
    with pytest.raises(FastSproutError, match="already owned"):
        await Boot(adapter).run()

    async with Module(Valid, Settings(value=11)) as valid:
        recovered = await valid.group.read()

    # then
    assert not adapter.started
    assert recovered == 11
    with pytest.raises(FastSproutError, match="closed"):
        await source.group.read()


async def test_failed_facade_startup_releases_its_groups() -> None:
    # given
    field, property_group = GroupService(), GroupService()
    cleaned: list[int] = []

    class Broken(Facade):
        group: GroupService = field

        @property
        def extra(self) -> GroupService:
            return property_group

    class Valid(Facade):
        group: GroupService = field
        extra: GroupService = property_group

    async def fail(facade: Broken, provider: ModuleProvider) -> None:
        assert facade.extra is property_group

        async def cleanup() -> AsyncIterator[int]:
            try:
                yield 1
            finally:
                cleaned.append(await facade.group.read())

        await provider().aresolve(Depends(cleanup), int)
        raise FastSproutError("startup failed")

    # when
    with pytest.raises(FastSproutError, match="startup failed"):
        async with AsyncExitStack() as resources:
            await open_facade(
                Module(Broken, Settings(value=7)),
                DependencyInjector(),
                resources,
                on_ready=fail,
            )

    async with Module(Valid, Settings(value=11)) as valid:
        values = await valid.group.read(), await valid.extra.read()

    # then
    assert cleaned == [7]
    assert values == (11, 11)


async def test_failed_startup_releases_accessed_private_group() -> None:
    # given
    group = GroupService()
    field = "_group"

    class Broken(Facade):
        def __init__(self) -> None:
            setattr(self, field, group)

    class Valid(Facade):
        service: GroupService = group

    async def fail(facade: Broken, provider: ModuleProvider) -> None:
        assert getattr(facade, field) is group
        raise FastSproutError("startup failed")

    # when
    with pytest.raises(FastSproutError, match="startup failed"):
        async with AsyncExitStack() as resources:
            await open_facade(
                Module(Broken), DependencyInjector(), resources, on_ready=fail
            )

    async with Module(Valid, Settings(value=11)) as valid:
        value = await valid.service.read()

    # then
    assert value == 11


async def test_failed_startup_restores_structural_function_field() -> None:
    # given
    instance = Contract()
    cleaned: list[int] = []
    saved: list[Callable[[], Awaitable[int]]] = []

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[Contract] = lambda: instance

    async def fail(facade: Contract, provider: ModuleProvider) -> None:
        assert await facade.value() == 7
        saved.append(facade.value)

        async def cleanup() -> AsyncIterator[int]:
            try:
                yield 1
            finally:
                cleaned.append(await facade.value())

        await provider().aresolve(Depends(cleanup), int)
        raise FastSproutError("startup failed")

    # when
    with pytest.raises(FastSproutError, match="startup failed"):
        async with AsyncExitStack() as resources:
            await open_facade(
                Module(Contract, Settings(value=7), configure=configure),
                DependencyInjector(),
                resources,
                on_ready=fail,
            )

    restored = instance.value is read_value
    async with Module(
        Contract, Settings(value=11), configure=configure
    ) as valid:
        value = await valid.value()

    # then
    assert cleaned == [7]
    assert restored
    assert value == 11
    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved[0]()
