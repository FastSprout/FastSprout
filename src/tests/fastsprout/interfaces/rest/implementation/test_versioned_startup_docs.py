from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class MissingError(Exception):
    pass


async def missing(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({}, status_code=404)


async def overridden(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({}, status_code=409)


@pytest.mark.asyncio
async def test_startup_handlers_are_isolated_by_module_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @rest.query
    async def exposed_first() -> str:
        raise MissingError()

    class First(Facade):
        first: Callable[..., Awaitable[str]] = exposed_first

    @rest.query
    async def exposed_second() -> str:
        raise MissingError()

    class Second(Facade):
        second: Callable[..., Awaitable[str]] = exposed_second

    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0" if facade is First else "2.0",
    )
    api = Rest()
    api.include(Module(First), Module(Second))
    app = api.asgi(Boot(api))

    async def startup() -> None:
        app.add_exception_handler(MissingError, missing)
        mount = next(
            route
            for route in app.routes
            if isinstance(route, Mount) and route.path == "/api/second/v2"
        )
        mounted = mount.app
        assert isinstance(mounted, FastAPI)

        async def local_handler(
            request: Request, error: Exception
        ) -> JSONResponse:
            return JSONResponse(
                {"version_app": request.app is mounted}, status_code=409
            )

        mounted.add_exception_handler(MissingError, local_handler)

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        one = (await client.get("/api/first/v1/openapi.json")).json()
        two = (await client.get("/api/second/v2/openapi.json")).json()
        first = await client.get("/api/first/v1/first")
        second = await client.get("/api/second/v2/second")
        mount = next(
            route
            for route in app.routes
            if isinstance(route, Mount) and route.path == "/api/second/v2"
        )
        async with AsyncClient(
            transport=ASGITransport(app=mount.app), base_url="http://test"
        ) as direct_client:
            direct = await direct_client.get("/second")

    responses_one = one["paths"]["/first"]["get"]["responses"]
    responses_two = two["paths"]["/second"]["get"]["responses"]
    assert "404" in responses_one and "409" not in responses_one
    assert "409" in responses_two and "404" not in responses_two
    assert (first.status_code, second.status_code) == (404, 409)
    assert direct.status_code == second.status_code
    assert direct.json() == second.json() == {"version_app": True}


@pytest.mark.asyncio
async def test_direct_openapi_after_serve_configures_handler() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise MissingError()

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    async def serve(app: FastAPI) -> None:
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        initial = mount.app.openapi()
        assert mount.app.openapi() is initial
        app.add_exception_handler(MissingError, missing)
        schema = mount.app.openapi()
        assert "404" in schema["paths"]["/item"]["get"]["responses"]
        assert mount.app.openapi() is schema
        mount.app.add_exception_handler(MissingError, overridden)
        changed = mount.app.openapi()
        responses = changed["paths"]["/item"]["get"]["responses"]
        assert "409" in responses and "404" not in responses

    api = Rest(serve=serve)
    api.include(Module(Public))
    await Boot(api).run()
