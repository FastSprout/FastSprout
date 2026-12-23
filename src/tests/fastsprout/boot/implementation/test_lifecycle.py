"""Verify that adapters stop before Boot releases shared resources."""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from pathlib import Path
from typing import Literal

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot import Hostable
from fastsprout.boot.implementation import Boot
from fastsprout.core import Depends, FastSproutError
from fastsprout.core.depends import DependsClass, inject_depends
from fastsprout.modular import Facade, Facadeable, Module, Moduleable

from .conftest import load_installed_module

type Declaration = Moduleable[Facadeable, BaseSettings]
type ExitMode = Literal["normal", "failure", "cancel", "peer_cancel"]


class Adapter:
    def __init__(
        self, run: Callable[[], Awaitable[None]], module: Declaration
    ) -> None:
        self.run = run
        self.modules: tuple[Declaration, ...] = (module,)
        self.host: Hostable | None = None

    def include(self, *modules: Declaration) -> None:
        self.modules += modules

    async def __call__(self, host: Hostable) -> None:
        self.host = host
        await self.run()


async def test_failed_startup_never_exposes_host_and_awaits_cleanup() -> None:
    # given
    starting = asyncio.Event()
    finish_startup = asyncio.Event()
    closing = asyncio.Event()
    finish_cleanup = asyncio.Event()
    failure = FastSproutError("startup failed")

    async def resource() -> AsyncGenerator[str, None]:
        try:
            yield "resource"
        finally:
            closing.set()
            await finish_cleanup.wait()

    async def initialize(value: str = Depends(resource)) -> str:
        assert value == "resource"
        starting.set()
        await finish_startup.wait()
        raise failure

    class Application(Facade):
        def __init__(self, value: str = Depends(initialize)) -> None:
            self.value = value

    async def serve() -> None:
        pytest.fail("An adapter received the host before startup succeeded")

    adapter = Adapter(serve, Module(Application))

    # when
    task = asyncio.create_task(Boot(adapter).run())
    try:
        async with asyncio.timeout(3):
            await starting.wait()
            assert adapter.host is None
            finish_startup.set()
            await closing.wait()

            # then
            assert adapter.host is None
            assert not task.done()
            finish_cleanup.set()
            with pytest.raises(FastSproutError) as caught:
                await task
            assert caught.value is failure
    finally:
        finish_cleanup.set()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exit_mode", ["normal", "failure", "cancel", "peer_cancel"]
)
async def test_adapters_stop_before_shared_resources_close(
    installed_modules: Path,
    exit_mode: ExitMode,
) -> None:
    # given
    package = load_installed_module("example_a")
    started = asyncio.Event()
    release = asyncio.Event()
    ready = asyncio.Event()

    async def worker() -> None:
        started.set()
        try:
            await release.wait()
        finally:
            package.events.append("adapter stopped")

    async def peer() -> None:
        await started.wait()
        ready.set()
        finish_peer(exit_mode)

    worker_adapter = Adapter(worker, package.module)
    boot = Boot(worker_adapter, Adapter(peer, package.module))

    # when
    async with asyncio.timeout(5):
        async with asyncio.TaskGroup() as tasks:
            result = tasks.create_task(wait_for_boot(boot, exit_mode))
            await ready.wait()
            assert worker_adapter.host is not None
            assert worker_adapter.host.active
            if exit_mode == "normal":
                assert package.events == ["open", "init"]
                release.set()
            elif exit_mode == "cancel":
                result.cancel()

    # then
    assert package.events == ["open", "init", "adapter stopped", "close"]
    assert result.cancelled() is (exit_mode in {"cancel", "peer_cancel"})
    assert worker_adapter.host is not None
    assert not worker_adapter.host.active
    with pytest.raises(FastSproutError) as error:
        worker_adapter.host.get(package.Public)
    assert isinstance(error.value, RuntimeError)


async def wait_for_boot(boot: Boot, exit_mode: ExitMode) -> None:
    if exit_mode == "failure":
        with pytest.RaisesGroup(
            pytest.RaisesExc(FastSproutError, match="adapter failed")
        ):
            await boot.run()
    else:
        await boot.run()


def finish_peer(exit_mode: ExitMode) -> None:
    if exit_mode == "failure":
        raise FastSproutError("adapter failed")
    if exit_mode == "peer_cancel":
        raise asyncio.CancelledError


class Lease:
    def __init__(self) -> None:
        self.closed = False


async def lease() -> AsyncGenerator[Lease, None]:
    value = Lease()
    try:
        yield value
    finally:
        value.closed = True


@action
async def use_lease(value: Lease = Depends(lease)) -> Lease:
    await asyncio.sleep(0)
    return value


def label_provider(label: str = "default") -> str:
    return label


class StartupFacade(Facade):
    def __init__(self, value: str = Depends(label_provider)) -> None:
        self.value = value


class RequestAdapter:
    def __init__(self) -> None:
        self.modules: tuple[Declaration, ...] = (Module(StartupFacade),)
        self.leases: list[Lease] = []
        self.closed_inside = False
        self.label = ""
        self.startup_label = ""

    def include(self, *modules: Declaration) -> None:
        self.modules += modules

    async def __call__(self, host: Hostable) -> None:
        self.startup_label = host.get(StartupFacade).value
        self.leases = list(await asyncio.gather(use_lease(), use_lease()))
        self.closed_inside = all(value.closed for value in self.leases)
        value = await inject_depends.aresolve(DependsClass(label_provider), str)
        assert isinstance(value, str)
        self.label = value


@action
async def start_boot(adapter: RequestAdapter, label: str = "parent") -> str:
    await Boot(adapter).run()
    value = await inject_depends.aresolve(DependsClass(label_provider), str)
    assert isinstance(value, str)
    return value


class TestAdapterInvocationScope:
    async def test_adapter_requests_do_not_share_callers_dependencies(
        self,
    ) -> None:
        # given
        adapter = RequestAdapter()

        # when
        parent_label = await start_boot(adapter)

        # then
        assert len(adapter.leases) == 2
        assert adapter.leases[0] is not adapter.leases[1]
        assert adapter.closed_inside
        assert adapter.startup_label == "default"
        assert adapter.label == "default"
        assert parent_label == "parent"
