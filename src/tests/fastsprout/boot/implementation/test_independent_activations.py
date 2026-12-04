"""Verify independent Boot activation lifetimes."""

import asyncio
from importlib import import_module
from pathlib import Path
from typing import Protocol

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, Depends, dataclass
from fastsprout.modular import Facadeable, Module

from .test_runtime import Adapter, Declaration


class SuffixSettingsable(Protocol):
    suffix: str


@pytest.mark.asyncio
async def test_independent_hosts_and_restarts_have_separate_activations(
    installed_modules: Path,
) -> None:
    # given
    example = import_module("example_b")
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
    events = import_module("example_a").events
    assert events == (["open", "init"] * 2 + ["close"] * 2) * 2


async def test_cancelling_one_host_keeps_the_other_active(
    installed_modules: Path,
) -> None:
    example = import_module("example_b")
    events = import_module("example_a").events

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
