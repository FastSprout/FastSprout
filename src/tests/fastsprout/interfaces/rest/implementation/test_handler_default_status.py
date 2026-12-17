from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.handler_docs import (
    handler_errors,
)
from fastsprout.modular import Facade, Module


class MissingError(Exception):
    pass


async def action() -> None:
    raise MissingError()


def test_finds_default_status_in_native_handler_response() -> None:
    async def handler(request: Request, error: Exception) -> Response:
        return RedirectResponse("/login")

    app = FastAPI()
    app.add_exception_handler(MissingError, handler)
    assert handler_errors(action, app) == {307}


def test_does_not_assume_default_with_dynamic_extra_arguments() -> None:
    async def positional(request: Request, error: Exception) -> Response:
        return RedirectResponse("/login", *request.state.args)

    async def status(request: Request, error: Exception) -> Response:
        return RedirectResponse("/login", status_code=request.state.code)

    async def nested(request: Request, error: Exception) -> Response:
        return RedirectResponse("/login", **{**request.state.options})

    app = FastAPI()
    for handler in (positional, status, nested):
        app.add_exception_handler(MissingError, handler)
        assert handler_errors(action, app) == set()


@pytest.mark.asyncio
async def test_default_handler_status_appears_in_openapi() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise MissingError()

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    @app.exception_handler(MissingError)
    async def handler(request: Request, error: Exception) -> Response:
        return RedirectResponse(
            *("/login",), **{**{}, "headers": {"x-example": "value"}}
        )

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get(
            "/api/public/v0/item", follow_redirects=False
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert response.status_code == 307
    assert response.headers["x-example"] == "value"
    assert "307" in schema["paths"]["/item"]["get"]["responses"]
