from collections.abc import Awaitable, Callable
from typing import Literal

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from httpx import ASGITransport, AsyncClient
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class ServiceError(Exception):
    pass


async def fail() -> str:
    raise ServiceError()


async def fail_http() -> str:
    raise HTTPException(404, "missing")


async def require_integer(value: int) -> int:
    return value


async def server_handler(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "unavailable"}, status_code=503)


async def generic_handler(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "failure"}, status_code=502)


async def specific_handler(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "specific"}, status_code=409)


@pytest.mark.asyncio
@pytest.mark.parametrize("intercept", [False, True])
async def test_parent_middleware_and_server_handler_match_native_order(
    intercept: bool,
) -> None:
    errors: list[str] = []

    async def on_error(request: Request, error: Exception) -> JSONResponse:
        errors.append(request.url.path)
        return JSONResponse({"root_app": request.app is app}, status_code=503)

    async def middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        try:
            return await call_next(request)
        except ServiceError:
            return JSONResponse(
                {"root_app": request.app is app}, status_code=409
            )

    class Public(Facade):
        item = rest.get("/item")(fail)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.get("/native")(fail)
    app.add_exception_handler(500, on_error)
    if intercept:
        app.middleware("http")(middleware)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        native = await client.get("/native")
        generated = await client.get("/api/public/v0/item")

    assert (
        generated.status_code
        == native.status_code
        == (409 if intercept else 503)
    )
    assert generated.json() == native.json() == {"root_app": True}
    assert errors == ([] if intercept else ["/native", "/api/public/v0/item"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("handlers", "debug", "expected"),
    [
        ("500", False, 503),
        ("exception-500", False, 503),
        ("500-exception", False, 502),
        ("specific", False, 409),
        ("500", True, 500),
    ],
)
async def test_server_handler_status_matches_fastapi(
    handlers: Literal["500", "exception-500", "500-exception", "specific"],
    debug: bool,
    expected: int,
) -> None:
    # given
    class Public(Facade):
        item = rest.get("/item")(fail)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI(debug=debug)
    native.get("/item")(fail)
    app.debug = debug
    for target in (native, app):
        if handlers == "exception-500":
            target.add_exception_handler(Exception, generic_handler)
        target.add_exception_handler(500, server_handler)
        if handlers == "500-exception":
            target.add_exception_handler(Exception, generic_handler)
        if handlers == "specific":
            target.add_exception_handler(ServiceError, specific_handler)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native, raise_app_exceptions=False),
            base_url="http://test",
        ) as native_client,
    ):
        response = await client.get("/api/public/v0/item")
        native_response = await native_client.get("/item")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert response.status_code == native_response.status_code == expected
    responses = schema["paths"]["/item"]["get"]["responses"]
    assert str(expected) in responses
    assert {"502", "503"} & responses.keys() == (
        {str(expected)} & {"502", "503"}
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("debug", [False, True])
async def test_server_handler_docs_follow_debug_changed_at_startup(
    debug: bool,
) -> None:
    # given
    class Public(Facade):
        item = rest.get("/item")(fail)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.debug = not debug
    app.add_exception_handler(500, server_handler)

    def startup() -> None:
        app.debug = debug

    app.router.add_event_handler("startup", startup)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        response = await client.get("/api/public/v0/item")

    # then
    responses = schema["paths"]["/item"]["get"]["responses"]
    assert response.status_code == (500 if debug else 503)
    assert ("503" in responses) is (not debug)


@pytest.mark.asyncio
async def test_direct_openapi_follows_debug_before_first_request() -> None:
    # given
    observed: list[bool] = []

    class Public(Facade):
        item = rest.get("/item")(fail)

    async def serve(app: FastAPI) -> None:
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        initial = mount.app.openapi()
        observed.append("503" in initial["paths"]["/item"]["get"]["responses"])
        app.debug = True
        updated = mount.app.openapi()
        observed.append("503" in updated["paths"]["/item"]["get"]["responses"])
        observed.append(mount.app.openapi() is updated)

    api = Rest(serve=serve)
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.add_exception_handler(500, server_handler)

    # when
    async with app.router.lifespan_context(app):
        await serve(app)

    # then
    assert observed == [True, False, True]


@pytest.mark.asyncio
@pytest.mark.parametrize("validation", [False, True])
@pytest.mark.parametrize("at_startup", [False, True])
async def test_removed_default_handler_matches_fastapi(
    validation: bool,
    at_startup: bool,
) -> None:
    # given
    class Public(Facade):
        item = rest.get("/item")(require_integer if validation else fail_http)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    native.get("/item")(require_integer if validation else fail_http)
    handler = RequestValidationError if validation else StarletteHTTPException
    for target in (native, app):
        target.add_exception_handler(500, server_handler)
        if at_startup:
            target.router.add_event_handler(
                "startup",
                lambda target=target: target.exception_handlers.pop(handler),
            )
        else:
            target.exception_handlers.pop(handler)

    # when
    async with (
        app.router.lifespan_context(app),
        native.router.lifespan_context(native),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native, raise_app_exceptions=False),
            base_url="http://test",
        ) as native_client,
    ):
        response = await client.get("/api/public/v0/item?value=bad")
        native_response = await native_client.get("/item?value=bad")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    responses = schema["paths"]["/item"]["get"]["responses"]
    assert (
        response.status_code
        == native_response.status_code
        == (503 if validation else 404)
    )
    assert response.content == native_response.content
    assert (
        response.headers["content-type"]
        == native_response.headers["content-type"]
    )
    assert ("503" if validation else "404") in responses
