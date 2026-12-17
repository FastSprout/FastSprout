import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Module

from .fixtures import CatalogVersion


@pytest.mark.asyncio
async def test_fastapi_servers_apply_to_versioned_openapi() -> None:
    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    app.servers = [{"url": "https://api.example.com/catalog"}]
    app.root_path_in_servers = False

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (
            await client.get("/api/catalog-version/v0/openapi.json")
        ).json()

    assert schema["servers"] == [{"url": "https://api.example.com/catalog"}]
    assert app.servers == [{"url": "https://api.example.com/catalog"}]


@pytest.mark.asyncio
async def test_versioned_openapi_does_not_change_parent_servers() -> None:
    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    app.servers = [{"url": "https://api.example.com"}]

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (
            await client.get("/api/catalog-version/v0/openapi.json")
        ).json()

    assert schema["servers"] == [
        {"url": "/api/catalog-version/v0"},
        {"url": "https://api.example.com"},
    ]
    assert app.servers == [{"url": "https://api.example.com"}]


@pytest.mark.asyncio
@pytest.mark.parametrize("override", [None, "assign", "append", "edit"])
async def test_openapi_servers_configured_during_startup(
    override: str | None,
) -> None:
    # given
    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    native = FastAPI()
    initial = {"url": "https://initial.example.com"}
    configured = {"url": "https://startup.example.com"}
    local = {"url": "https://version.example.com"}
    app.servers = [initial]

    async def startup() -> None:
        mounted = app.routes[-1]
        assert isinstance(mounted, Mount) and isinstance(mounted.app, FastAPI)
        if override == "assign":
            mounted.app.servers = [initial]
        if override == "append":
            mounted.app.servers.append(local)
        if override == "edit":
            mounted.app.servers[0]["description"] = "Version only"
        app.servers = [configured]
        native.servers = {
            None: [configured],
            "assign": [initial],
            "append": [initial, local],
            "edit": [initial | {"description": "Version only"}],
        }[override]

    app.router.add_event_handler("startup", startup)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(
                app=native, root_path="/api/catalog-version/v0"
            ),
            base_url="http://test",
        ) as native_client,
    ):
        actual = await client.get("/api/catalog-version/v0/openapi.json")
        expected = await native_client.get(
            "/api/catalog-version/v0/openapi.json"
        )

    # then
    assert actual.status_code == expected.status_code == 200
    assert actual.json()["servers"] == expected.json()["servers"]
    assert app.servers == [configured]
    assert "description" not in initial


@pytest.mark.asyncio
@pytest.mark.parametrize("include_root", [True, False])
async def test_openapi_uses_current_servers_when_regenerating_schema(
    include_root: bool,
) -> None:
    # given
    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    app.root_path_in_servers = include_root

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        first = await client.get("/api/catalog-version/v0/openapi.json")
        app.servers = [{"url": "https://new.example.com"}]
        cached = await client.get("/api/catalog-version/v0/openapi.json")
        mounted = app.routes[-1]
        assert isinstance(mounted, Mount) and isinstance(mounted.app, FastAPI)
        mounted.app.openapi_schema = None
        refreshed = await client.get("/api/catalog-version/v0/openapi.json")

    # then
    assert (
        first.status_code == cached.status_code == refreshed.status_code == 200
    )
    prefix = [{"url": "/api/catalog-version/v0"}] if include_root else []
    assert first.json().get("servers", []) == prefix
    assert cached.json() == first.json()
    assert refreshed.json()["servers"] == [*prefix, *app.servers]


@pytest.mark.asyncio
async def test_root_path_in_servers_follows_native_fastapi() -> None:
    # given
    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    native = FastAPI()

    async def startup() -> None:
        app.root_path_in_servers = native.root_path_in_servers = False

    app.router.add_event_handler("startup", startup)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(
                app=native, root_path="/api/catalog-version/v0"
            ),
            base_url="http://test",
        ) as native_client,
    ):
        for enabled in (None, True, False):
            if enabled is not None:
                app.root_path_in_servers = native.root_path_in_servers = enabled
            actual = await client.get("/api/catalog-version/v0/openapi.json")
            expected = await native_client.get(
                "/api/catalog-version/v0/openapi.json"
            )

            # then
            assert actual.status_code == expected.status_code == 200
            assert actual.json().get("servers") == expected.json().get(
                "servers"
            )

        mounted = app.routes[-1]
        assert isinstance(mounted, Mount) and isinstance(mounted.app, FastAPI)
        mounted.app.root_path_in_servers = True
        override = await client.get("/api/catalog-version/v0/openapi.json")
        assert override.json()["servers"] == [
            {"url": "/api/catalog-version/v0"}
        ]
        assert app.root_path_in_servers is False
