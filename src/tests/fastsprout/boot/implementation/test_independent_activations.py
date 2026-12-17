"""Verify independent Boot activation lifetimes."""

import asyncio
from pathlib import Path
from typing import Protocol

import pytest

from fastsprout.actions import action
from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import (
    Context,
    DependencyInjector,
    Depends,
    FastSproutError,
    Schema,
    dataclass,
)
from fastsprout.modular import Facade, Facadeable, Module

from .conftest import load_installed_module
from .test_runtime import Adapter, Declaration


class SuffixSettingsable(Protocol):
    suffix: str


@pytest.mark.asyncio
async def test_independent_hosts_and_restarts_have_separate_activations(
    installed_modules: Path,
) -> None:
    # given
    example = load_installed_module("example_b")
    barrier = asyncio.Barrier(4)

    class TrackingAdapter(Adapter):
        def __init__(self, module: Declaration) -> None:
            super().__init__(module)
            self.facades: list[Facadeable] = []

        async def __call__(self, host: Hostable) -> None:
            public = host.get(example.Public)
            self.facades.append(public)
            self.values.append(public.result)
            await barrier.wait()

    first = Module(
        example.Public,
        example.Settings(suffix="1"),
        configure=example.configure,
    )
    second = Module(
        example.Public,
        example.Settings(suffix="2"),
        configure=example.configure,
    )
    a, b = TrackingAdapter(first), TrackingAdapter(first)
    c, d = TrackingAdapter(second), TrackingAdapter(second)
    hosts = (Boot(a, b), Boot(c, d))

    # when
    for _ in range(2):
        await asyncio.gather(*(host.run() for host in hosts))

    # then
    assert a.values == b.values == ["A1", "A1"]
    assert c.values == d.values == ["A2", "A2"]
    for index in range(2):
        assert a.facades[index] is b.facades[index]
        assert c.facades[index] is d.facades[index]
    assert (
        len({id(facade) for adapter in (a, c) for facade in adapter.facades})
        == 4
    )
    events = load_installed_module("example_a").events
    assert events == (["open", "init"] * 2 + ["close"] * 2) * 2


async def test_cancelling_one_host_keeps_the_other_active(
    installed_modules: Path,
) -> None:
    example = load_installed_module("example_b")
    events = load_installed_module("example_a").events

    @dataclass
    class Extra:
        async def __call__(
            self, settings: SuffixSettingsable = Depends(example.Settings)
        ) -> str:
            return f":{settings.suffix}"

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[str] = Extra()

    class WaitingAdapter(Adapter):
        def __init__(self, module: Declaration) -> None:
            super().__init__(module)
            self.started = asyncio.Event()
            self.release = asyncio.Event()

        async def __call__(self, host: Hostable) -> None:
            public = host.get(example.Public)
            self.started.set()
            await self.release.wait()
            self.values.append(public.result)

    first = WaitingAdapter(
        Module(
            example.Public, example.Settings(suffix="1"), configure=configure
        )
    )
    second = WaitingAdapter(
        Module(
            example.Public, example.Settings(suffix="2"), configure=configure
        )
    )
    tasks = (
        asyncio.create_task(Boot(first).run()),
        asyncio.create_task(Boot(second).run()),
    )
    try:
        async with asyncio.timeout(3):
            await asyncio.gather(first.started.wait(), second.started.wait())
            tasks[0].cancel()
            with pytest.raises(asyncio.CancelledError):
                await tasks[0]
            assert events.count("close") == 1
            assert not tasks[1].done()
            second.release.set()
            await tasks[1]
    finally:
        tasks[0].cancel()
        tasks[1].cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    assert first.values == []
    assert second.values == ["A2:2"]
    assert events.count("close") == 2


@dataclass
class Request(Schema):
    value: str


async def inner_request() -> Request:
    return Request("inner")


inner_context: Request = Context(inner_request)


class Public(Facade):
    def __init__(self, request: Request = inner_context) -> None:
        self.request = request


class ReadRequest(Adapter):
    request: Request

    def __init__(self, barrier: asyncio.Barrier) -> None:
        super().__init__(Module(Public))
        self.barrier = barrier

    async def __call__(self, host: Hostable) -> None:
        self.request = host.get(Public).request
        await self.barrier.wait()


async def test_nested_hosts_resolve_request_context_independently() -> None:
    barrier = asyncio.Barrier(2)

    async def outer_request() -> Request:
        adapter = ReadRequest(barrier)
        await Boot(adapter).run()
        return Request(f"outer:{adapter.request.value}")

    outer_context: Request = Context(outer_request)
    current_context: Request = Context(Request)

    @action
    async def read(request: Request = current_context) -> Request:
        return request

    @action
    async def invoke(request: Request = outer_context) -> Request:
        first, second = await asyncio.gather(read(), read())
        assert first is second is request
        return request

    async with asyncio.timeout(3):
        first, second = await asyncio.gather(invoke(), invoke())

    assert first.value == second.value == "outer:inner"
    assert first is not second


async def test_failed_startup_does_not_close_an_independent_host(
    installed_modules: Path,
) -> None:
    example = load_installed_module("example_b")
    events = load_installed_module("example_a").events
    failure = FastSproutError("consumer startup failed")

    def fail(injector: DependencyInjector) -> None:
        assert isinstance(injector, DependencyInjector)
        raise failure

    class WaitingAdapter(Adapter):
        def __init__(self, module: Declaration) -> None:
            super().__init__(module)
            self.started = asyncio.Event()
            self.release = asyncio.Event()

        async def __call__(self, host: Hostable) -> None:
            public = host.get(example.Public)
            self.started.set()
            await self.release.wait()
            self.values.append(public.result)

    good = WaitingAdapter(
        Module(
            example.Public,
            example.Settings(suffix="good"),
            configure=example.configure,
        )
    )
    bad = Adapter(
        Module(example.Public, example.Settings(suffix="bad"), configure=fail)
    )
    task = asyncio.create_task(Boot(good).run())
    try:
        async with asyncio.timeout(3):
            await good.started.wait()
            with pytest.raises(FastSproutError) as error:
                await Boot(bad).run()
            assert error.value is failure
            assert events.count("close") == 1
            assert not task.done()
            good.release.set()
            await task
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    assert good.values == ["Agood"]
    assert bad.values == []
    assert events.count("open") == events.count("close") == 2
