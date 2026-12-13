"""Facade dependencies reuse their module's active facade."""

import asyncio
import sys
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import AsyncExitStack

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import (
    DependencyInjector,
    Depends,
    FastSproutError,
    dataclass,
)
from fastsprout.core.depends.invocation import stream_dependencies
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    value: str = "default"


class Public(Facade):
    @action
    async def read(self, settings: Settings = Depends()) -> tuple[int, str]:
        return id(self), settings.value

    @action
    async def indirect(self) -> tuple[int, str]:
        return await call()


@action
async def call(
    result: tuple[int, str] = Depends(Public.read),
) -> tuple[int, str]:
    return result


@pytest.mark.parametrize(
    "registry", ["dependency_providers", "dependency_overrides"]
)
async def test_class_method_dependency_uses_the_active_facade(
    registry: str,
) -> None:
    # given
    cleanup: list[tuple[int, str]] = []
    configured: list[DependencyInjector] = []
    original_overrides: dict[Callable[..., object], Callable[..., object]] = {}

    constructed: list[Public] = []

    async def create() -> AsyncIterator[Public]:
        facade = Public()
        constructed.append(facade)
        try:
            yield facade
        finally:
            if facade is constructed[0]:
                cleanup.append(await call())

    def configure(injector: DependencyInjector) -> None:
        configured.append(injector)
        getattr(injector, registry)[Public] = create
        original_overrides.update(injector.dependency_overrides)

    module = Module(Public, Settings(value="owned"), configure=configure)

    # when
    async with module as public:
        actual = await public.indirect()

    # then
    assert actual == (id(public), "owned")
    assert cleanup == [actual]
    assert constructed == [public]
    assert configured[0].dependency_overrides == original_overrides


async def test_uncached_resources_can_open_concurrently() -> None:
    # given
    ready = asyncio.Event()
    opened: list[tuple[int, str]] = []
    closed: list[tuple[int, str]] = []

    async def resource(
        settings: Settings = Depends(),
    ) -> AsyncIterator[tuple[int, str]]:
        value = (len(opened), settings.value)
        opened.append(value)
        try:
            if len(opened) == 2:
                ready.set()
            await ready.wait()
            yield value
        finally:
            closed.append(value)

    @action
    class ConcurrentActions:
        async def read(
            self, value: tuple[int, str] = Depends(resource, use_cache=False)
        ) -> tuple[int, str]:
            return value

        async def both(self) -> list[tuple[int, str]]:
            return list(await asyncio.gather(self.read(), self.read()))

    class Concurrent(Facade):
        actions: ConcurrentActions

    # when
    async with Module(Concurrent, Settings(value="owned")) as public:
        async with asyncio.timeout(1):
            results = await public.actions.both()

    # then
    assert results == opened == [(0, "owned"), (1, "owned")]
    assert sorted(closed) == results


@pytest.mark.parametrize("fail_in_cleanup", [False, True])
async def test_module_closes_a_stream_started_during_cleanup(  # noqa: C901
    fail_in_cleanup: bool,
) -> None:
    # given
    pending = AsyncExitStack()
    closed: list[str] = []
    errors: list[BaseException | None] = []
    failure = FastSproutError("module failed")

    class Empty(Facade):
        pass

    @stream_dependencies
    async def values(
        settings: Settings = Depends(),
    ) -> AsyncGenerator[str, None]:
        try:
            yield settings.value
        finally:
            closed.append(settings.value)
            errors.append(sys.exception())

    async def outer() -> AsyncIterator[str]:
        try:
            yield "outer"
        finally:
            closed.append("outer")

    async def create(parent: str = Depends(outer)) -> AsyncIterator[Empty]:
        assert parent == "outer"
        try:
            yield Empty()
        finally:
            stream = values()
            pending.push_async_callback(stream.aclose)
            assert await anext(stream) == "owned"
            if fail_in_cleanup:
                raise failure

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[Empty] = create

    # when
    async with pending:
        with pytest.raises(FastSproutError) as caught:
            async with Module(
                Empty, Settings(value="owned"), configure=configure
            ):
                if not fail_in_cleanup:
                    raise failure

        # then
        assert closed == ["owned", "outer"]
        assert caught.value is failure
        assert errors == [failure]


async def test_unhashable_provider_uses_own_module_settings() -> None:
    # given
    class OwnSettings(BaseSettings):
        value: int

    @dataclass
    class Provider:
        offset: int

        def __call__(self, settings: OwnSettings = Depends()) -> int:
            return settings.value + self.offset

    provider = Provider(2)

    @action
    class Actions:
        async def read(self, value: int = Depends(provider)) -> int:
            return value

    class Public(Facade):
        actions: Actions

        def __init__(self) -> None:
            self.actions = Actions()

    async def run(value: int) -> int:
        async with Module(Public, OwnSettings(value=value)) as facade:
            return await facade.actions.read()

    # when
    results = await asyncio.gather(run(5), run(9))

    # then
    assert results == [7, 11]
