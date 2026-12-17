"""A resource closes under the same module configuration that opened it."""

import asyncio
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from functools import partial

import pytest

from fastsprout.actions import action
from fastsprout.core import (
    DependencyInjector,
    Depends,
    FastSproutError,
    inject_depends,
)
from fastsprout.modular import Facade, Module

from .test_facade_method_settings import Settings, module_label

resource_label = ContextVar("resource_label", default="")


def observed_resource(
    seen: list[tuple[str, BaseException | None]],
) -> Iterator[int]:
    owner = inject_depends.resolve(Depends(), Settings).label
    token = resource_label.set(owner)
    seen.append((owner, None))
    try:
        yield 1
    finally:
        label = inject_depends.resolve(Depends(), Settings).label
        assert resource_label.get() == owner
        resource_label.reset(token)
        seen.append((label, sys.exception()))


async def invoke(coro: Awaitable[int], child_task: bool) -> int:
    return await (asyncio.ensure_future(coro) if child_task else coro)


@pytest.mark.parametrize("child_task", [False, True])
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("error", [None, ValueError, asyncio.CancelledError])
async def test_nested_resource_cleanup_uses_its_owner(
    asynchronous: bool, error: type[BaseException] | None, child_task: bool
) -> None:
    seen: list[tuple[str, BaseException | None]] = []
    failure = error("request stopped") if error else None

    resource = partial(observed_resource, seen)

    async def async_resource() -> AsyncIterator[int]:
        task = asyncio.current_task()
        try:
            with contextmanager(resource)() as value:
                yield value
        finally:
            assert asyncio.current_task() is task

    supplied: int = Depends(async_resource if asynchronous else resource)

    @action
    async def open_resource(value: int = supplied) -> int:
        return value

    class Catalog(Facade):
        open: Callable[[], Awaitable[int]] = open_resource

    @action
    async def prepare_quote(catalog: Catalog, value: int = supplied) -> None:
        assert await invoke(catalog.open(), child_task) == value == 1
        assert inject_depends.resolve(Depends(module_label), str) == "orders"
        if failure is not None:
            raise failure

    class Orders(Facade):
        quote: Callable[[Catalog], Awaitable[None]] = prepare_quote

    async with (
        Module(Catalog, Settings(label="catalog")) as catalog,
        Module(Orders, Settings(label="orders")) as orders,
    ):
        with pytest.raises(error) if error else nullcontext() as caught:
            await orders.quote(catalog)
        assert (caught.value if caught is not None else None) is failure

    assert resource_label.get() == ""
    assert seen == [
        ("orders", None),
        ("catalog", None),
        ("catalog", None if child_task else failure),
        ("orders", failure),
    ]


class PendingCatalog(Facade):
    def __init__(self, pending: asyncio.Task[int]) -> None:
        self.pending = pending


@pytest.mark.parametrize("direct", [False, True])
async def test_resource_finishing_after_module_close_is_not_delivered(
    direct: bool,
) -> None:
    # given
    opening = asyncio.Event()
    release = asyncio.Event()
    closed: list[tuple[BaseException | None, bool]] = []

    async def resource() -> AsyncIterator[int]:
        task = asyncio.current_task()
        opening.set()
        await release.wait()
        try:
            yield 1
        finally:
            closed.append((sys.exception(), asyncio.current_task() is task))

    @action
    async def child(value: int = Depends(resource)) -> int:
        pytest.fail(
            f"Action received a resource after module shutdown: {value}"
        )

    def configure(injector: DependencyInjector) -> None:
        async def provide() -> PendingCatalog:
            resolve = (
                injector.aresolve(Depends(resource), int) if direct else child()
            )
            pending = asyncio.create_task(resolve)
            await opening.wait()
            return PendingCatalog(pending)

        injector.dependency_providers[PendingCatalog] = provide

    # when
    async with asyncio.timeout(3):
        async with Module(PendingCatalog, configure=configure) as catalog:
            assert not catalog.pending.done()
        release.set()
        with pytest.raises(FastSproutError, match="module has closed") as error:
            await catalog.pending

    # then
    assert closed == [(error.value, True)]
