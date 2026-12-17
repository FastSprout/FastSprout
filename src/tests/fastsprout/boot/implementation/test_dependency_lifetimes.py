"""Verify dependency startup and cleanup order."""

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import nullcontext
from functools import partial, wraps

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, FastSproutError

from .conftest import load_installed_module
from .test_runtime import Adapter


async def recorded_resource(
    name: str, events: list[str], errors: list[BaseException | None]
) -> AsyncIterator[str]:
    events.append(f"{name}-open")
    try:
        yield name.upper()
    finally:
        events.append(f"{name}-close")
        errors.append(sys.exception())


@pytest.mark.parametrize(
    ("failure", "values"),
    [(None, ["ABB"]), (FastSproutError("consumer failed"), [])],
)
@pytest.mark.usefixtures("installed_modules")
async def test_dependency_resources_close_in_reverse_order(
    failure: FastSproutError | None,
    values: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
    events = first.events
    errors: list[BaseException | None] = []

    def configure_dependency(injector: DependencyInjector) -> None:
        injector.dependency_providers[first.resource] = partial(
            recorded_resource, "a", events, errors
        )

    def configure(injector: DependencyInjector) -> None:
        events.append("configured")
        injector.dependency_providers[str] = partial(
            recorded_resource, "b", events, errors
        )

    original_init = second.Public.__init__

    @wraps(original_init)
    def initialize(self: object, *args: object, **kwargs: object) -> None:
        original_init(self, *args, **kwargs)
        events.append("b-init")
        if failure is not None:
            raise failure

    monkeypatch.setattr(second.Public, "__init__", initialize)
    monkeypatch.setattr(first.module, "configure", configure_dependency)
    selected = second.module
    monkeypatch.setattr(selected, "configure", configure)
    adapter = Adapter(selected)
    expectation = (
        pytest.raises(FastSproutError, match="consumer failed")
        if failure is not None
        else nullcontext()
    )

    # when
    with expectation:
        await Boot(adapter).run()

    # then
    assert events == [
        "a-open",
        "init",
        "configured",
        "b-open",
        "b-init",
        "b-close",
        "a-close",
    ]
    assert adapter.values == values
    assert errors == [failure, failure]


@pytest.mark.usefixtures("installed_modules")
async def test_cancellation_during_consumer_startup_closes_resources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
    events = first.events
    errors: list[BaseException | None] = []
    started = asyncio.Event()

    async def resource() -> AsyncIterator[str]:
        events.append("b-open")
        try:
            started.set()
            await asyncio.Event().wait()
            yield "B"
        finally:
            events.append("b-close")
            errors.append(sys.exception())

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[str] = resource

    monkeypatch.setattr(second.module, "configure", configure)

    # when
    task = asyncio.create_task(Boot(Adapter(second.module)).run())
    await asyncio.wait_for(started.wait(), timeout=1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError) as caught:
        await task

    # then
    assert events == ["open", "init", "b-open", "b-close", "close"]
    assert errors == [caught.value]


@pytest.mark.usefixtures("installed_modules")
async def test_cleanup_error_preserves_cancellation_and_closes_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
    events = first.events
    started = asyncio.Event()
    cancellation: list[asyncio.CancelledError] = []
    failure = FastSproutError("consumer cleanup failed")

    async def resource() -> AsyncIterator[str]:
        events.append("b-open")
        try:
            yield "B"
        finally:
            if isinstance(error := sys.exception(), asyncio.CancelledError):
                cancellation.append(error)
                events.append("b-close")
                raise failure

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[str] = resource

    class WaitingAdapter(Adapter):
        async def __call__(self, host: Hostable) -> None:
            started.set()
            await asyncio.Event().wait()

    monkeypatch.setattr(second.module, "configure", configure)
    task = asyncio.create_task(Boot(WaitingAdapter(second.module)).run())
    await asyncio.wait_for(started.wait(), timeout=2)
    task.cancel()
    with pytest.raises(FastSproutError) as error:
        await task

    assert error.value is failure
    assert len(cancellation) == 1
    assert error.value.__context__ is cancellation[0]
    assert events == ["open", "init", "b-open", "b-close", "close"]


@pytest.mark.usefixtures("installed_modules")
async def test_adapter_errors_survive_consumer_cleanup_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
    events = first.events
    started = asyncio.Event()
    errors: list[BaseException | None] = []
    adapter_failure = FastSproutError("adapter failed")
    peer_failure = FastSproutError("peer shutdown failed")
    cleanup_failure = FastSproutError("module cleanup failed")

    async def resource() -> AsyncIterator[str]:
        events.append("b-open")
        try:
            yield "B"
        finally:
            events.append("b-close")
            errors.append(sys.exception())
            raise cleanup_failure

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[str] = resource

    class Peer(Adapter):
        async def __call__(self, host: Hostable) -> None:
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                assert host.get(second.Public).result == "ABB"
                events.append("peer stopped")
                raise peer_failure

    class Failed(Adapter):
        async def __call__(self, host: Hostable) -> None:
            await started.wait()
            raise adapter_failure

    monkeypatch.setattr(second.module, "configure", configure)
    adapters = (Peer(second.module), Failed(second.module))

    # when
    async with asyncio.timeout(2):
        with pytest.raises(FastSproutError) as caught:
            await Boot(*adapters).run()

    # then
    assert caught.value is cleanup_failure
    original = caught.value.__context__
    assert isinstance(original, ExceptionGroup)
    assert set(original.exceptions) == {adapter_failure, peer_failure}
    assert errors == [original]
    assert events == [
        "open",
        "init",
        "b-open",
        "peer stopped",
        "b-close",
        "close",
    ]
