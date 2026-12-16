from collections.abc import Awaitable, Callable, Coroutine
from functools import partial

import pytest
from fastapi import APIRouter, Request, Response
from fastapi.responses import PlainTextResponse
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .fixtures import CatalogVersion


@pytest.mark.asyncio
@pytest.mark.parametrize("override", [None, "Read today's price."])
async def test_partial_action_uses_its_function_description(
    override: str | None,
) -> None:
    async def quote(currency: str) -> str:
        """Read a price in the configured currency."""
        return currency

    fixed_quote = partial(quote, "EUR")
    if override is not None:
        fixed_quote.__doc__ = override

    class Public(Facade):
        price = rest.get("/price")(fixed_quote)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/price")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert response.json() == "EUR"
    operation = schema["paths"]["/price"]["get"]
    assert operation["description"] == (override or quote.__doc__)
    assert "parameters" not in operation


@pytest.mark.asyncio
async def test_fastapi_metadata_applies_to_versioned_openapi() -> None:
    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    app.title = "Catalog"
    app.summary = "Catalog API"
    app.description = "Public catalog"
    app.terms_of_service = "https://example.com/terms"
    app.contact = {"name": "Support"}
    app.license_info = {"name": "MIT"}
    app.openapi_tags = [{"name": "catalog", "description": "Catalog routes"}]
    app.openapi_external_docs = {"url": "https://example.com/docs"}

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (
            await client.get("/api/catalog-version/v0/openapi.json")
        ).json()

    assert schema["info"] == {
        "title": "Catalog",
        "summary": "Catalog API",
        "description": "Public catalog",
        "termsOfService": "https://example.com/terms",
        "contact": {"name": "Support"},
        "license": {"name": "MIT"},
        "version": "0",
    }
    assert schema["tags"] == app.openapi_tags
    assert schema["externalDocs"] == app.openapi_external_docs


@pytest.mark.asyncio
async def test_fastapi_docs_settings_apply_to_versioned_api() -> None:
    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    app.docs_url = "/reference"
    app.redoc_url = None
    app.swagger_ui_parameters = {"displayRequestDuration": True}
    app.swagger_ui_oauth2_redirect_url = "/auth/callback"
    app.swagger_ui_init_oauth = {"clientId": "catalog"}

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        docs = await client.get("/api/catalog-version/v0/reference")
        old_docs = await client.get("/api/catalog-version/v0/docs")
        redoc = await client.get("/api/catalog-version/v0/redoc")
        redirect = await client.get("/api/catalog-version/v0/auth/callback")

    assert docs.status_code == 200
    assert '"displayRequestDuration": true' in docs.text
    assert "/api/catalog-version/v0/openapi.json" in docs.text
    assert "/api/catalog-version/v0/auth/callback" in docs.text
    assert '"clientId": "catalog"' in docs.text
    assert redirect.status_code == 200
    assert old_docs.status_code == redoc.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("openapi_url", ["/schema.json", "", None])
async def test_openapi_url_applies_to_versioned_api(
    openapi_url: str | None,
) -> None:
    # given
    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    app.openapi_url = openapi_url

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = await client.get(
            f"/api/catalog-version/v0{openapi_url or '/openapi.json'}"
        )
        docs = await client.get("/api/catalog-version/v0/docs")

    # then
    if openapi_url:
        assert schema.status_code == 200
        assert "/health" in schema.json()["paths"]
        assert f"/api/catalog-version/v0{openapi_url}" in docs.text
    else:
        assert schema.status_code == docs.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("server_status", [500, "500"])
async def test_fastapi_router_defaults_apply_to_versioned_actions(
    server_status: int | str,
) -> None:
    @rest.query
    async def read_message() -> str:
        return "ready"

    class Public(Facade):
        message: Callable[[], Awaitable[str]] = read_message

    def operation_id(route: APIRoute) -> str:
        return f"catalog_{route.name}"

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.default_response_class = PlainTextResponse
    app.router.responses = {
        418: {"description": "Unavailable"},
        server_status: {"description": "Custom server error"},
    }
    app.router.generate_unique_id_function = operation_id

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/message")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert response.text == "ready"
    assert response.headers["content-type"].startswith("text/plain")
    operation = schema["paths"]["/message"]["get"]
    assert operation["operationId"] == "catalog_message"
    assert operation["responses"]["418"]["description"] == "Unavailable"
    assert operation["responses"]["500"]["description"] == "Custom server error"


@pytest.mark.asyncio
async def test_fastapi_router_and_webhook_configuration_is_preserved() -> None:
    callbacks = APIRouter()

    @callbacks.post("/notify")
    async def notify() -> None:
        pass

    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    app.router.deprecated = True
    app.router.tags = ["catalog"]
    app.router.redirect_slashes = False
    app.router.callbacks = callbacks.routes

    @app.webhooks.post("updated")
    async def updated() -> None:
        pass

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get(
            "/api/catalog-version/v0/health/", follow_redirects=False
        )
        schema = (
            await client.get("/api/catalog-version/v0/openapi.json")
        ).json()

    operation = schema["paths"]["/health"]["get"]
    assert response.status_code == 404
    assert operation["deprecated"] is True
    assert operation["tags"] == ["catalog"]
    assert operation["callbacks"]["notify"]["/notify"]["post"]
    assert schema["webhooks"]["updated"]["post"]


@pytest.mark.asyncio
@pytest.mark.parametrize("strict", [False, True])
async def test_fastapi_content_type_and_schema_visibility(strict: bool) -> None:
    @rest.post()
    async def submit_body(body: dict[str, int]) -> dict[str, int]:
        return body

    class Public(Facade):
        submit: Callable[[dict[str, int]], Awaitable[dict[str, int]]] = (
            submit_body
        )

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.strict_content_type = strict
    app.router.include_in_schema = False

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.post(
            "/api/public/v0/submit", content=b'{"value": 3}'
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert response.status_code == (422 if strict else 200)
    assert "/submit" not in schema["paths"]


@pytest.mark.asyncio
async def test_custom_fastapi_route_class_applies_to_versioned_actions() -> (
    None
):
    class CustomRoute(APIRoute):
        def get_route_handler(
            self,
        ) -> Callable[[Request], Coroutine[None, None, Response]]:
            handler = super().get_route_handler()

            async def handle(request: Request) -> Response:
                response = await handler(request)
                response.headers["x-route"] = "custom"
                return response

            return handle

    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    app.router.route_class = CustomRoute

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/catalog-version/v0/health")

    assert response.status_code == 200
    assert response.headers["x-route"] == "custom"
