from collections.abc import AsyncIterator, Callable
from functools import wraps

import pytest
from fastapi import BackgroundTasks
from fastapi.exceptions import FastAPIError
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


def trace[**P](
    function: Callable[P, AsyncIterator[int]],
) -> Callable[P, AsyncIterator[int]]:
    @wraps(function)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> AsyncIterator[int]:
        async for value in function(*args, **kwargs):
            yield value

    return wrapped


@pytest.mark.asyncio
async def test_decorated_stream_suppresses_background_failure() -> None:
    # given
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        try:
            yield 3
        except RuntimeError:
            events.append("suppressed")
        finally:
            events.append("closed")

    def fail() -> None:
        raise RuntimeError("background failed")

    @trace
    @rest.query
    async def exposed_values(
        background: BackgroundTasks, value: int = Depends(resource)
    ) -> AsyncIterator[int]:
        background.add_task(fail)
        yield value

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(FastAPIError, match="Response not awaited"):
            await client.get("/api/public/v0/values")

    # then
    assert events == ["suppressed", "closed"]
