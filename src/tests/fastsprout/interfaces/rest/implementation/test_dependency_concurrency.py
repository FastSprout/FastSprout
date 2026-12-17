import asyncio
from collections.abc import AsyncIterator, Callable
from inspect import signature
from typing import Annotated, cast

import pytest
from fastapi import Depends, Request

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.asyncio
@pytest.mark.skipif(
    "max_concurrency" not in signature(Depends).parameters,
    reason="FastAPI dependency concurrency is unavailable",
)
async def test_native_and_versioned_routes_share_request_dependency_limit() -> (
    None
):
    entered: asyncio.Queue[str] = asyncio.Queue()
    closed: list[str] = []
    hold = asyncio.Event()
    native_started = asyncio.Event()

    async def resource(request: Request) -> AsyncIterator[str]:
        path = request.url.path
        entered.put_nowait(path)
        try:
            yield path
        finally:
            closed.append(path)

    marker = cast(Callable[..., object], Depends)(
        resource, scope="request", max_concurrency=1
    )

    async def endpoint(
        path: Annotated[str, marker], block: bool = False
    ) -> str:
        if block:
            await hold.wait()
        return path

    class Public(Facade):
        guarded = rest.get("/guarded")(endpoint)

    async def mark_native_request() -> None:
        native_started.set()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.get("/native", dependencies=[Depends(mark_native_request)])(endpoint)

    generated = "/api/public/v0/guarded"
    async with TestRest(app) as client:
        first = asyncio.create_task(client.get(f"{generated}?block=true"))
        try:
            assert await asyncio.wait_for(entered.get(), 2) == generated
            waiting = asyncio.create_task(client.get("/native"))
            try:
                await asyncio.wait_for(native_started.wait(), 2)
                with pytest.raises(TimeoutError):
                    await asyncio.wait_for(entered.get(), 0.05)
            finally:
                waiting.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await waiting
        finally:
            hold.set()
            result = await first
        assert result.status_code == 200 and result.json() == generated

        native = await asyncio.wait_for(client.get("/native"), 2)
        assert native.status_code == 200 and native.json() == "/native"
        assert entered.get_nowait() == "/native"
        assert entered.empty()

    assert closed == [generated, "/native"]
