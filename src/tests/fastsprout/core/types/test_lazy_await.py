import asyncio

import pytest

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types import LazyAwait


async def test_cancelling_a_waiter_does_not_cancel_resolution() -> None:
    # given
    ready = asyncio.Event()
    waiting = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def factory() -> int:
        nonlocal calls
        calls += 1
        ready.set()
        await release.wait()
        return 42

    lazy = LazyAwait(factory)

    async def wait() -> int:
        waiting.set()
        return await lazy

    # when
    async with asyncio.timeout(2), asyncio.TaskGroup() as tasks:
        resolving = tasks.create_task(lazy.resolve())
        await ready.wait()
        waiter = tasks.create_task(wait())
        await waiting.wait()
        waiter.cancel()
        release.set()

    # then
    assert waiter.cancelled()
    assert resolving.result() == await lazy == 42
    assert calls == 1


async def test_lazy_await_magic_attrs_error():
    # given
    async def func():
        await asyncio.sleep(0)

    # when
    lazy_await = LazyAwait(func)
    # then

    with pytest.raises(AttributeError) as error:
        _ = lazy_await.__magic__
    assert isinstance(error.value, FastSproutError)
    assert not hasattr(lazy_await, "__magic__")


async def test_lazy_await_magic_attrs_sync():
    # given

    async def func():
        await asyncio.sleep(0)

    # when
    lazy_await = LazyAwait(func)
    # then
    lazy_await.sync_call()


async def test_lazy_await_magic_attrs_async():
    # given

    async def func():
        await asyncio.sleep(0)

    # when
    lazy_await = LazyAwait(func)
    # then
    with pytest.raises(AttributeError):
        await lazy_await.async_call_sleep(0)


async def test_lazy_await_repr():
    # given

    async def func():
        await asyncio.sleep(0)

    # when
    lazy_await = LazyAwait(func)
    # then
    assert repr(lazy_await) == "<LazyAwait pending>"
    await lazy_await
    assert repr(lazy_await) == "<LazyAwait None>"


async def test_lazy_await_resolves_awaitable_attr():
    # given
    class Target:
        async def value(self) -> int:
            await asyncio.sleep(0)
            return 1

    async def func() -> Target:
        return Target()

    # when
    lazy_await = LazyAwait(func)
    # then
    assert await lazy_await.value() == 1


async def test_lazy_await_resolves_sync_attr():
    # given
    class Target:
        def value(self) -> int:
            return 1

    async def func() -> Target:
        return Target()

    # when
    lazy_await = LazyAwait(func)
    # then
    assert await lazy_await.value() == 1


async def test_lazy_await_resolves_chained_lazy_attr():
    # given
    class Target:
        def value(self) -> LazyAwait[int]:
            async def inner() -> int:
                return 1

            return LazyAwait(inner)

    async def func() -> Target:
        return Target()

    # when
    lazy_await = LazyAwait(func)
    # then
    assert await lazy_await.value() == 1
