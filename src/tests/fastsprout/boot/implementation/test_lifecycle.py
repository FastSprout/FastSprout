"""Verify that adapters stop before Boot releases shared resources."""

import asyncio
from collections.abc import Awaitable, Callable
from importlib import import_module
from pathlib import Path
from typing import Literal

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot import Hostable
from fastsprout.boot.implementation import Boot
from fastsprout.core import FastSproutError
from fastsprout.modular import Facadeable, Moduleable

type Declaration = Moduleable[Facadeable, BaseSettings]


class Adapter:
    def __init__(
        self, run: Callable[[], Awaitable[None]], module: Declaration
    ) -> None:
        self.run = run
        self.modules = (module,)

    def include(self, *modules: Declaration) -> None:
        self.modules += modules

    async def __call__(self, host: Hostable) -> None:
        await self.run()


@pytest.mark.asyncio
@pytest.mark.parametrize("exit_mode", ["normal", "failure", "cancel"])
async def test_adapters_stop_before_shared_resources_close(
    installed_modules: Path,
    exit_mode: Literal["normal", "failure", "cancel"],
) -> None:
    # given
    package = import_module("example_a")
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

    boot = Boot(Adapter(worker, package.module), Adapter(peer, package.module))

    # when
    async with asyncio.timeout(5):
        async with asyncio.TaskGroup() as tasks:
            result = tasks.create_task(wait_for_boot(boot, exit_mode))
            await ready.wait()
            if exit_mode == "normal":
                assert package.events == ["open", "init"]
                release.set()
            elif exit_mode == "cancel":
                result.cancel()

    # then
    assert package.events == ["open", "init", "adapter stopped", "close"]
    assert result.cancelled() is (exit_mode == "cancel")


async def wait_for_boot(
    boot: Boot, exit_mode: Literal["normal", "failure", "cancel"]
) -> None:
    if exit_mode == "failure":
        with pytest.RaisesGroup(
            pytest.RaisesExc(FastSproutError, match="adapter failed")
        ):
            await boot.run()
    else:
        await boot.run()


def finish_peer(exit_mode: Literal["normal", "failure", "cancel"]) -> None:
    if exit_mode == "failure":
        raise FastSproutError("adapter failed")
