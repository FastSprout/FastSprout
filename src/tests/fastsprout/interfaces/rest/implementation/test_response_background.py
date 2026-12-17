from collections.abc import AsyncIterator, Awaitable, Callable
from functools import partial

import pytest
from fastapi import BackgroundTasks, Depends, FastAPI
from fastapi.responses import PlainTextResponse
from httpx import ASGITransport, AsyncClient
from starlette.background import BackgroundTask

from fastsprout.boot import Boot
from fastsprout.core import Depends as ActionDepends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


async def resource(events: list[str]) -> AsyncIterator[str]:
    events.append("open")
    try:
        yield "body"
    except RuntimeError as error:
        events.append(str(error))
        raise
    finally:
        events.append("close")


async def run(events: list[str], fail: bool, name: str) -> None:
    assert events == ["open"]
    events.append(name)
    if fail:
        raise RuntimeError("background failed")


async def get(application: FastAPI, url: str) -> tuple[int, str]:
    async with (
        application.router.lifespan_context(application),
        AsyncClient(
            transport=ASGITransport(
                app=application, raise_app_exceptions=False
            ),
            base_url="http://test",
        ) as client,
    ):
        response = await client.get(url)
        return response.status_code, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize("fail", [False, True])
async def test_raw_response_background_matches_fastapi(
    explicit: bool, fail: bool
) -> None:
    events: list[str] = []
    provider = partial(resource, events)
    background = partial(run, events, fail)

    def reply(tasks: BackgroundTasks, value: str) -> PlainTextResponse:
        tasks.add_task(background, "injected")
        return PlainTextResponse(
            value,
            background=BackgroundTask(background, "explicit")
            if explicit
            else None,
        )

    native = FastAPI()

    @native.get("/item")
    async def native_item(
        tasks: BackgroundTasks, value: str = Depends(provider)
    ) -> PlainTextResponse:
        return reply(tasks, value)

    @rest.query
    async def exposed_item(
        tasks: BackgroundTasks, value: str = ActionDepends(provider)
    ) -> PlainTextResponse:
        return reply(tasks, value)

    class Public(Facade):
        item: Callable[..., Awaitable[PlainTextResponse]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    assert await get(native, "/item") == (200, "body")
    expected = events.copy()
    events.clear()
    assert await get(app, "/api/public/v0/item") == (200, "body")
    assert events == expected
    expected = ["open", "explicit" if explicit else "injected"]
    if fail:
        expected.append("background failed")
    assert events == [*expected, "close"]
