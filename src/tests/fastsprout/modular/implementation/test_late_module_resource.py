"""Module shutdown rejects resources acquired after its startup scope closes."""

import asyncio
from collections.abc import AsyncIterator, Iterator

import pytest

from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.core.depends import DependsClass
from fastsprout.modular import Facade, Module


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_paused_startup_dependency_cannot_open_resource_after_shutdown(
    asynchronous: bool,
) -> None:
    # given
    opening, resume = asyncio.Event(), asyncio.Event()
    calls: list[str] = []
    pending: list[asyncio.Task[int]] = []

    async def wait() -> None:
        opening.set()
        await resume.wait()

    def resource(start: None = Depends(wait)) -> Iterator[int]:
        calls.append("open")
        yield 1

    async def async_resource(start: None = Depends(wait)) -> AsyncIterator[int]:
        calls.append("open")
        yield 1

    selected = async_resource if asynchronous else resource

    def configure(injector: DependencyInjector) -> None:
        pending.append(
            asyncio.create_task(injector.aresolve(DependsClass(selected), int))
        )

    # when
    async with asyncio.timeout(2):
        async with Module(Facade, configure=configure):
            await opening.wait()
        resume.set()
        with pytest.raises(FastSproutError, match="module has closed"):
            await pending[0]

    # then
    assert calls == []
