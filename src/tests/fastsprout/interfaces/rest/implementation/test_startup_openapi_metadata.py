from collections.abc import Awaitable, Callable
from functools import partial

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.openapi.utils import get_openapi
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@rest.query
async def read_health() -> str:
    return "ok"


class Public(Facade):
    health: Callable[[], Awaitable[str]] = read_health


def custom_schema(app: FastAPI) -> dict[str, object]:
    return get_openapi(
        title=app.title,
        version=app.version,
        routes=app.routes,
        webhooks=app.webhooks.routes,
    )


def cached_custom_schema(app: FastAPI) -> dict[str, object]:
    if app.openapi_schema is None:
        app.openapi_schema = custom_schema(app)
    return app.openapi_schema


async def webhook_event() -> None:
    pass


@pytest.mark.asyncio
@pytest.mark.parametrize("override_server_flag", [False, True])
async def test_custom_openapi_uses_version_specific_metadata(
    override_server_flag: bool,
) -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.title = "Root"
    app.description = "Root description"
    app.contact = {"name": "Root contact"}

    def customize() -> dict[str, object]:
        assert app.contact is not None
        app.contact["name"] = "Version contact"
        schema = get_openapi(
            title=app.title,
            description=app.description,
            version=app.version,
            routes=app.routes,
            contact=app.contact,
        )
        schema["x-root-path-in-servers"] = app.root_path_in_servers
        return schema

    app.openapi = customize
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        mount.app.title = "Version"
        mount.app.description = "Version description"
        if override_server_flag:
            mount.app.root_path_in_servers = False
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert schema["info"]["title"] == "Version"
    assert schema["info"]["description"] == "Version description"
    assert schema["info"]["contact"] == {"name": "Version contact"}
    assert schema["x-root-path-in-servers"] is not override_server_flag
    assert app.title == "Root"
    assert app.description == "Root description"
    assert app.contact == {"name": "Root contact"}
    assert app.root_path_in_servers is True


@pytest.mark.asyncio
async def test_startup_metadata_matches_native_fastapi() -> None:
    native = FastAPI()
    native.add_api_route("/health", lambda: "ok")
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def startup() -> None:
        for application in (native, app):
            application.title = "Catalog"
            application.description = "Catalog API"
            application.summary = "Products"
            application.terms_of_service = "https://example.com/terms"
            application.contact = {"name": "Support"}
            application.license_info = {"name": "MIT"}
            application.openapi_tags = [{"name": "catalog"}]
            application.openapi_external_docs = {"url": "https://example.com"}
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        assert mount.app.openapi()["info"]["title"] == "Catalog"

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as expected,
    ):
        actual = (await client.get("/api/public/v0/openapi.json")).json()
        native_schema = (await expected.get("/openapi.json")).json()

    for key in (
        "title",
        "summary",
        "description",
        "termsOfService",
        "contact",
        "license",
    ):
        assert actual["info"][key] == native_schema["info"][key]
    assert actual["tags"] == native_schema["tags"]
    assert actual["externalDocs"] == native_schema["externalDocs"]


@pytest.mark.asyncio
async def test_startup_keeps_version_specific_title() -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def startup() -> None:
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        mount.app.title = app.title
        app.title = "Other"

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert schema["info"]["title"] == "FastSprout API"


@pytest.mark.asyncio
@pytest.mark.parametrize("override", [False, True])
async def test_openapi_version_changed_during_startup(override: bool) -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def startup() -> None:
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        if override:
            mount.app.openapi_version = app.openapi_version
        app.openapi_version = "3.1.1"

    original = app.openapi_version
    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert schema["openapi"] == (original if override else "3.1.1")


@pytest.mark.asyncio
@pytest.mark.parametrize("override", [False, True])
@pytest.mark.parametrize("custom", [False, True])
async def test_regenerated_openapi_uses_current_metadata(
    override: bool, custom: bool
) -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI(title=app.title)

    if custom:
        app.openapi = partial(cached_custom_schema, app)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        if override:
            mount.app.title = native.title = "Local"
        url = "/api/public/v0/openapi.json"
        original_title = native.openapi()["info"]["title"]
        assert (await client.get(url)).json()["info"]["title"] == original_title
        app.title = "Updated"
        native.title = original_title if override else app.title
        assert (await client.get(url)).json()["info"]["title"] == original_title

        native.openapi_schema = mount.app.openapi_schema = None
        regenerated = (await client.get(url)).json()
        assert regenerated["info"]["title"] == native.openapi()["info"]["title"]


@pytest.mark.asyncio
@pytest.mark.parametrize("override", [False, True])
@pytest.mark.parametrize("custom", [False, True])
async def test_webhooks_replaced_during_startup(
    override: bool, custom: bool
) -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    original = app.webhooks
    if custom:
        app.openapi = partial(custom_schema, app)

    async def startup() -> None:
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        if override:
            mount.app.webhooks = original
        replacement = APIRouter()
        replacement.add_api_route("/event", webhook_event, methods=["POST"])
        app.webhooks = replacement

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert ("/event" in schema.get("webhooks", {})) is not override


@pytest.mark.asyncio
async def test_custom_server_metadata_before_first_request() -> None:
    async def serve(app: FastAPI) -> None:
        app.title = "Catalog"
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            schema = (await client.get("/api/public/v0/openapi.json")).json()
        assert schema["info"]["title"] == "Catalog"

    api = Rest(serve=serve)
    api.include(Module(Public))
    await Boot(api).run()
