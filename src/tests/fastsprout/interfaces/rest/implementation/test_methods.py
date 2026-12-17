from collections.abc import Awaitable, Callable
from typing import get_args

import pytest
from fastapi import status
from httpx import ASGITransport, AsyncClient
from starlette.exceptions import StarletteDeprecationWarning

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.status import HttpStatus
from fastsprout.modular import Facade, Module


def test_typed_status_names_cover_fastapi_statuses() -> None:
    native = {name for name in dir(status) if name.startswith("HTTP_")}
    assert native <= set(get_args(HttpStatus.__value__))


@pytest.mark.asyncio
async def test_head_options_and_trace_methods() -> None:
    # given
    @rest.head("/resource")
    async def exposed_head() -> None:
        return None

    @rest.options("/resource")
    async def exposed_options() -> str:
        return "options"

    @rest.trace("/resource")
    async def exposed_trace() -> str:
        return "trace"

    class Public(Facade):
        head: Callable[..., Awaitable[None]] = exposed_head

        options: Callable[..., Awaitable[str]] = exposed_options

        trace: Callable[..., Awaitable[str]] = exposed_trace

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
        head = await client.head("/api/public/v0/resource")
        options = await client.options("/api/public/v0/resource")
        trace = await client.request("TRACE", "/api/public/v0/resource")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert head.status_code == options.status_code == trace.status_code == 200
    assert not head.content
    assert options.json() == "options" and trace.json() == "trace"
    assert set(schema["paths"]["/resource"]) == {"head", "options", "trace"}


@pytest.mark.asyncio
@pytest.mark.parametrize("visible", [True, False])
async def test_connect_dispatch_matches_native_fastapi(visible: bool) -> None:
    async def reject() -> str:
        return "Tunnel not allowed"

    class Public(Facade):
        connect = rest.connect(
            "/tunnel",
            status_code="HTTP_403_FORBIDDEN",
            operation_id="tunnel",
            summary="Tunnel",
            include_in_schema=visible,
        )(reject)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.add_api_route(
        "/native",
        reject,
        methods=["CONNECT"],
        status_code=403,
        operation_id="tunnel",
        summary="Tunnel",
        include_in_schema=visible,
        responses={500: {"description": "Internal Server Error"}},
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        native = await client.request("CONNECT", "/native")
        generated = await client.request("CONNECT", "/api/public/v0/tunnel")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert generated.status_code == native.status_code == 403
    assert generated.json() == native.json() == "Tunnel not allowed"
    expected = app.openapi()["paths"].get("/native")
    assert schema["paths"].get("/tunnel") == expected
    assert (expected is not None) is visible


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("HTTP_413_REQUEST_ENTITY_TOO_LARGE", 413),
        ("HTTP_414_REQUEST_URI_TOO_LONG", 414),
        ("HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE", 416),
        ("HTTP_422_UNPROCESSABLE_ENTITY", 422),
    ],
)
async def test_fastapi_legacy_status_names_remain_usable(
    name: HttpStatus, code: int
) -> None:
    # given
    @rest.post("/legacy", status_code=name)
    async def exposed_legacy() -> str:
        return "invalid"

    class Public(Facade):
        legacy: Callable[..., Awaitable[str]] = exposed_legacy

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    with pytest.warns(StarletteDeprecationWarning):
        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            response = await client.post("/api/public/v0/legacy")
            schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert response.status_code == code
    assert str(code) in schema["paths"]["/legacy"]["post"]["responses"]
