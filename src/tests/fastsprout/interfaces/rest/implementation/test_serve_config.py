from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_serve_configures_exception_handler_before_first_request() -> (
    None
):
    class MissingError(FastSproutError):
        pass

    @rest.query
    async def exposed_item() -> str:
        raise MissingError("missing")

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    async def serve(app: FastAPI) -> None:
        @app.exception_handler(MissingError)
        async def missing(request: Request, error: Exception) -> JSONResponse:
            return JSONResponse({"detail": str(error)}, status_code=404)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/api/public/v0/item")
            schema = (await client.get("/api/public/v0/openapi.json")).json()
        assert response.status_code == 404
        assert response.json() == {"detail": "missing"}
        assert "404" in schema["paths"]["/item"]["get"]["responses"]

    api = Rest(serve=serve)
    api.include(Module(Public))
    await Boot(api).run()


@pytest.mark.asyncio
async def test_serve_replaces_exception_handler_mapping() -> None:
    class MissingError(FastSproutError):
        pass

    @rest.query
    async def exposed_item() -> str:
        raise MissingError("missing")

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    async def serve(app: FastAPI) -> None:
        async def missing(request: Request, error: Exception) -> JSONResponse:
            return JSONResponse({"detail": str(error)}, status_code=404)

        app.exception_handlers = {
            **app.exception_handlers,
            MissingError: missing,
        }
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/api/public/v0/item")
        assert response.status_code == 404

    api = Rest(serve=serve)
    api.include(Module(Public))
    await Boot(api).run()


@pytest.mark.asyncio
async def test_versioned_exception_handler_does_not_change_parent() -> None:
    class MissingError(FastSproutError):
        pass

    @rest.query
    async def exposed_item() -> str:
        raise MissingError("missing")

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    async def serve(app: FastAPI) -> None:
        @app.exception_handler(MissingError)
        async def parent_missing(
            request: Request, error: Exception
        ) -> JSONResponse:
            return JSONResponse({"detail": str(error)}, status_code=409)

        mounted = next(
            route for route in app.routes if isinstance(route, Mount)
        )
        versioned = mounted.app
        assert isinstance(versioned, FastAPI)

        @versioned.exception_handler(MissingError)
        async def missing(request: Request, error: Exception) -> JSONResponse:
            return JSONResponse({"detail": str(error)}, status_code=404)

        assert app.exception_handlers[MissingError] is parent_missing
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/api/public/v0/item")
        assert response.status_code == 404

    api = Rest(serve=serve)
    api.include(Module(Public))
    await Boot(api).run()


@pytest.mark.asyncio
async def test_removed_versioned_handler_stays_removed() -> None:
    class MissingError(FastSproutError):
        pass

    @rest.query
    async def exposed_item() -> str:
        return "ok"

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    @app.exception_handler(MissingError)
    async def missing(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=404)

    async with app.router.lifespan_context(app):
        mounted = next(
            route for route in app.routes if isinstance(route, Mount)
        )
        versioned = mounted.app
        assert isinstance(versioned, FastAPI)
        del versioned.exception_handlers[MissingError]
        versioned.build_middleware_stack()
        assert MissingError not in versioned.exception_handlers
        assert app.exception_handlers[MissingError] is missing
