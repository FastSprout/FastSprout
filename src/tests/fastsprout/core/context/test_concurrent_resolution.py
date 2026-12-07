"""Concurrent callers resolve invocation context without leaking providers."""

import asyncio

import pytest

from fastsprout.core import Context, Schema, inject_depends


class Request(Schema): ...


async def test_concurrent_callers_share_the_context_provider() -> None:
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def provider() -> Request:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return Request()

    default: Request = Context(provider)
    alternate: Request = Context(Request)

    @inject_depends
    async def read(value: Request = default) -> Request:
        return value

    @inject_depends
    async def read_alternate(value: Request = alternate) -> Request:
        return value

    @inject_depends
    async def run() -> tuple[Request, Request]:
        first = asyncio.create_task(read())
        await started.wait()

        second = asyncio.create_task(read_alternate())
        await asyncio.sleep(0)
        assert calls == 1
        assert not second.done()
        release.set()
        return await first, await second

    first, second = await asyncio.wait_for(run(), timeout=2)
    assert first is second
    assert calls == 1


async def test_cancelled_provider_allows_another_caller_to_retry() -> None:
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def provider() -> Request:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return Request()

    default: Request = Context(provider)
    alternate: Request = Context(Request)

    @inject_depends
    async def read(value: Request = default) -> Request:
        return value

    @inject_depends
    async def read_alternate(value: Request = alternate) -> Request:
        return value

    @inject_depends
    async def run() -> Request:
        first = asyncio.create_task(read())
        await started.wait()

        second = asyncio.create_task(read_alternate())
        await asyncio.sleep(0)
        assert calls == 1
        assert not second.done()
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        release.set()
        return await second

    assert isinstance(await asyncio.wait_for(run(), timeout=2), Request)
    assert calls == 1
