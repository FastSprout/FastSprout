from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from fastapi import APIRouter, FastAPI, WebSocket

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
@pytest.mark.parametrize("docs", [False, True])
@pytest.mark.parametrize(
    ("register", "message"),
    [
        (
            lambda *args, **kwargs: None,
            "REST registration did not create an API route",
        ),
        (
            lambda *args, required, **kwargs: None,
            "missing a required argument: 'required'",
        ),
    ],
)
async def test_missing_api_route_reports_framework_error(
    docs: bool,
    register: Callable[..., None],
    message: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    @rest.query
    async def health() -> bool:
        return True

    class Public(Facade):
        check: Callable[[], Awaitable[bool]] = health

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.openapi_url = "/openapi.json" if docs else None
    monkeypatch.setattr(APIRouter, "add_api_route", register)

    # when
    with pytest.raises(FastSproutError) as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert str(error.value).endswith(message)


@pytest.mark.asyncio
@pytest.mark.parametrize("docs", [False, True])
async def test_missing_websocket_route_reports_framework_error(
    docs: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    async def handle_chat(websocket: WebSocket) -> None:
        await websocket.accept()

    class Public(Facade):
        chat = rest.websocket("/chat")(handle_chat)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.openapi_url = "/openapi.json" if docs else None
    monkeypatch.setattr(
        FastAPI, "add_api_websocket_route", lambda *a, **k: None
    )

    # when
    with pytest.raises(FastSproutError) as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert str(error.value) == "REST registration did not create an API route"


@pytest.mark.asyncio
async def test_missing_api_route_after_existing_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    @rest.query
    async def first() -> bool:
        return True

    @rest.query
    async def second() -> bool:
        return True

    class Public(Facade):
        one: Callable[[], Awaitable[bool]] = first
        two: Callable[[], Awaitable[bool]] = second

    original = APIRouter.add_api_route

    def omit_second(
        router: APIRouter, path: str, *args: Any, **kwargs: Any
    ) -> None:
        if path != "/two":
            original(router, path, *args, **kwargs)

    monkeypatch.setattr(APIRouter, "add_api_route", omit_second)
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.openapi_url = None

    # when
    with pytest.raises(FastSproutError) as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert str(error.value) == "REST registration did not create an API route"


@pytest.mark.asyncio
async def test_missing_websocket_route_after_existing_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    async def first(websocket: WebSocket) -> None:
        await websocket.accept()

    async def second(websocket: WebSocket) -> None:
        await websocket.accept()

    class Public(Facade):
        one = rest.websocket("/one")(first)
        two = rest.websocket("/two")(second)

    original = FastAPI.add_api_websocket_route

    def omit_second(
        application: FastAPI, path: str, *args: Any, **kwargs: Any
    ) -> None:
        if path != "/two":
            original(application, path, *args, **kwargs)

    monkeypatch.setattr(FastAPI, "add_api_websocket_route", omit_second)
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.openapi_url = None

    # when
    with pytest.raises(FastSproutError) as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert str(error.value) == "REST registration did not create an API route"
