import asyncio
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.openapi.utils import get_openapi
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.openapi import (
    RootFastAPI,
    versioned_openapi,
)
from fastsprout.modular import Facade, Module


@rest.query
async def read_health() -> bool:
    return True


class Public(Facade):
    health: Callable[[], Awaitable[bool]] = read_health


def test_custom_openapi_assignments_are_local_to_version() -> None:
    parent = RootFastAPI()
    child = FastAPI()
    original_router = parent.router
    original_title = parent.title
    original_openapi_version = parent.openapi_version
    replacement = APIRouter()

    def customize() -> dict[str, object]:
        parent.router = replacement
        parent.version = "custom"
        parent.servers = [{"url": "/custom"}]
        parent.title = "Custom title"
        parent.openapi_version = "3.1.1"
        return {"version": parent.version}

    parent.openapi = customize
    assert versioned_openapi(parent, child) == {"version": "custom"}
    assert child.router is replacement
    assert child.version == "custom"
    assert child.servers == [{"url": "/custom"}]
    assert child.title == "Custom title"
    assert child.openapi_version == "3.1.1"
    assert parent.router is original_router
    assert parent.version != "custom"
    assert parent.servers == []
    assert parent.title == original_title
    assert parent.openapi_version == original_openapi_version
    assert vars(parent)["router"] is original_router
    assert vars(parent)["version"] == parent.version
    assert vars(parent)["servers"] == []


def test_custom_openapi_uses_local_documentation_urls() -> None:
    # given
    parent = RootFastAPI()
    child = FastAPI(
        openapi_url="/version.json",
        docs_url="/version-docs",
        redoc_url=None,
        swagger_ui_oauth2_redirect_url="/version-callback",
    )

    def customize() -> dict[str, object]:
        values: dict[str, object] = {
            "schema": parent.openapi_url,
            "swagger": parent.docs_url,
            "redoc": parent.redoc_url,
            "oauth": parent.swagger_ui_oauth2_redirect_url,
        }
        parent.openapi_url = "/custom.json"
        return values

    parent.openapi = customize

    # when
    urls = versioned_openapi(parent, child)

    # then
    assert urls == {
        "schema": "/version.json",
        "swagger": "/version-docs",
        "redoc": None,
        "oauth": "/version-callback",
    }
    assert child.openapi_url == "/custom.json"
    assert parent.openapi_url == "/openapi.json"


def test_custom_openapi_scopes_are_isolated_between_threads() -> None:
    parent = RootFastAPI()
    first = FastAPI(title="First", version="1")
    second = FastAPI(title="Second", version="2")
    barrier = Barrier(2, timeout=5)

    def customize() -> dict[str, object]:
        barrier.wait()
        return {"version": parent.version, "title": parent.title}

    parent.openapi = customize
    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(versioned_openapi, parent, first)
        two = pool.submit(versioned_openapi, parent, second)
        assert one.result() == {"version": "1", "title": "First"}
        assert two.result() == {"version": "2", "title": "Second"}


@pytest.mark.asyncio
async def test_custom_openapi_applies_to_versioned_actions() -> None:
    # given
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    original = app.openapi

    def customize() -> dict[str, object]:
        schema = original()
        schema["x-project"] = "catalog"
        return schema

    app.openapi = customize

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert "/health" in schema["paths"]
    assert schema.get("x-project") == "catalog"


@pytest.mark.asyncio
async def test_custom_openapi_uses_version_routes_and_separate_cache() -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    @app.get("/native")
    async def native() -> bool:
        return True

    def customize() -> dict[str, object]:
        if app.openapi_schema is None:
            app.openapi_schema = get_openapi(
                title=app.title, version=app.version, routes=app.routes
            )
            app.openapi_schema["x-project"] = "catalog"
        return app.openapi_schema

    app.openapi = customize
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        versioned = (await client.get("/api/public/v0/openapi.json")).json()
        assert app.openapi_schema is None
        root = app.openapi()
        repeated = (await client.get("/api/public/v0/openapi.json")).json()
    assert "/health" in versioned["paths"]
    assert "/native" not in versioned["paths"]
    assert versioned["info"]["version"] == "0"
    assert versioned["x-project"] == "catalog"
    assert "/native" in root["paths"]
    assert "/health" not in root["paths"]
    assert repeated == versioned


@pytest.mark.asyncio
async def test_custom_openapi_keeps_versions_separate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @rest.query
    async def exposed_first() -> bool:
        return True

    class First(Facade):
        first: Callable[..., Awaitable[bool]] = exposed_first

    @rest.query
    async def exposed_second() -> bool:
        return True

    class Second(Facade):
        second: Callable[..., Awaitable[bool]] = exposed_second

    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0" if facade is First else "2.0",
    )
    api = Rest()
    api.include(Module(First), Module(Second))
    app = api.asgi(Boot(api))

    def customize() -> dict[str, object]:
        if app.openapi_schema is None:
            app.openapi_schema = get_openapi(
                title=app.title,
                version=app.version,
                routes=app.router.routes,
                servers=app.servers,
            )
        return app.openapi_schema

    app.openapi = customize
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        one, two = await asyncio.gather(
            client.get("/api/first/v1/openapi.json"),
            client.get("/api/second/v2/openapi.json"),
        )
        first, second = one.json(), two.json()
        assert app.openapi_schema is None
        assert app.servers == []
    assert first["info"]["version"] == "1"
    assert second["info"]["version"] == "2"
    assert set(first["paths"]) == {"/first"}
    assert set(second["paths"]) == {"/second"}
    assert {"url": "/api/first/v1"} in first["servers"]
    assert {"url": "/api/second/v2"} in second["servers"]


@pytest.mark.asyncio
async def test_custom_openapi_failure_restores_parent_context() -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    parent_version = app.version

    def broken() -> dict[str, object]:
        assert app.version == "0"
        raise ValueError("bad schema")

    app.openapi = broken
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(ValueError, match="bad schema"):
            await client.get("/api/public/v0/openapi.json")
        assert app.version == parent_version
        assert app.openapi_schema is None


@pytest.mark.asyncio
async def test_custom_openapi_task_does_not_inherit_version_context() -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    original = app.openapi
    tasks: list[asyncio.Task[str]] = []

    async def read_version() -> str:
        await asyncio.sleep(0)
        return app.version

    def customize() -> dict[str, object]:
        tasks.append(asyncio.create_task(read_version()))
        return original()

    parent_version = app.version
    app.openapi = customize
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        await client.get("/api/public/v0/openapi.json")
        assert await tasks[0] == parent_version
