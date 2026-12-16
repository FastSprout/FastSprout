from asyncio import current_task
from collections.abc import AsyncIterator, Callable
from functools import wraps

import pytest
from fastapi import BackgroundTasks
from httpx import ASGITransport, AsyncClient
from starlette.types import Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.core import Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


def decorate[**P](
    function: Callable[P, AsyncIterator[int]],
) -> Callable[P, AsyncIterator[int]]:
    @wraps(function)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> AsyncIterator[int]:
        async for item in function(*args, **kwargs):
            yield item

    return wrapped


@pytest.mark.asyncio
@pytest.mark.parametrize("version", ["2.3", "2.4"])
@pytest.mark.parametrize("with_background", [False, True])
async def test_decorated_stream_resource_lifetime(
    version: str, with_background: bool
) -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        owner = current_task()
        events.append("open")
        try:
            yield 1
        finally:
            assert current_task() is owner
            events.append("close")

    @decorate
    @rest.query
    async def exposed_values(
        background: BackgroundTasks, value: int = Depends(resource)
    ) -> AsyncIterator[int]:
        if with_background:
            background.add_task(events.append, "background")
        yield value

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": version}
        await app(scope, receive, send)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/values")

    assert response.content == b"1\n"
    assert events == [
        "open",
        *(["background"] if with_background else []),
        "close",
    ]
