from collections.abc import Awaitable, Callable
from functools import partial

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@rest.query
async def exposed_health() -> bool:
    return True


class CatalogVersion(Facade):
    health: Callable[..., Awaitable[bool]] = exposed_health


def openapi_with_swagger_options(
    app: FastAPI, openapi: Callable[[], dict[str, object]], *, reset: bool
) -> dict[str, object]:
    schema = {
        **openapi(),
        "x-schema-url": app.openapi_url,
        "x-oauth": app.swagger_ui_init_oauth,
        "x-ui": app.swagger_ui_parameters,
    }
    if reset:
        del app.swagger_ui_init_oauth
        del app.swagger_ui_parameters
    else:
        app.swagger_ui_init_oauth = {"clientId": "from-schema"}
        app.swagger_ui_parameters = {"displayRequestDuration": False}
    return schema


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("override", "reset"), [(True, False), (False, False), (True, True)]
)
async def test_swagger_uses_current_ui_configuration(
    override: bool, reset: bool
) -> None:
    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    native = FastAPI(title="Initial")
    app.title = native.title
    app.openapi = partial(
        openapi_with_swagger_options, app, app.openapi, reset=reset
    )

    def configure(target: FastAPI) -> None:
        target.title = "Updated"
        target.openapi_url = "/schema.json"
        target.swagger_ui_oauth2_redirect_url = "/auth/callback"
        target.swagger_ui_parameters = {"displayRequestDuration": True}
        target.swagger_ui_init_oauth = {"clientId": "catalog"}

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as native_client,
    ):
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        if override:
            mount.app.title = native.title
            mount.app.openapi_url = native.openapi_url
            mount.app.swagger_ui_oauth2_redirect_url = (
                native.swagger_ui_oauth2_redirect_url
            )
            mount.app.swagger_ui_parameters = None
            mount.app.swagger_ui_init_oauth = None

        assert (
            "Initial - Swagger UI"
            in (await client.get("/api/catalog-version/v0/docs")).text
        )
        configure(app)
        if not override:
            configure(native)

        actual = (await client.get("/api/catalog-version/v0/docs")).text
        expected = (await native_client.get("/docs")).text
        assert actual.replace("/api/catalog-version/v0/", "/") == expected

        actual_redoc = (await client.get("/api/catalog-version/v0/redoc")).text
        expected_redoc = (await native_client.get("/redoc")).text
        assert (
            actual_redoc.replace("/api/catalog-version/v0/", "/")
            == expected_redoc
        )

        response = await client.get("/api/catalog-version/v0/openapi.json")
        assert response.status_code == 200
        assert response.json()["x-schema-url"] == native.openapi_url
        assert response.json()["x-oauth"] == native.swagger_ui_init_oauth
        assert response.json()["x-ui"] == native.swagger_ui_parameters
        assert mount.app.swagger_ui_init_oauth == {
            "clientId": "catalog" if reset else "from-schema"
        }
        assert mount.app.swagger_ui_parameters == {
            "displayRequestDuration": reset
        }
        assert app.swagger_ui_init_oauth == {"clientId": "catalog"}
        assert app.swagger_ui_parameters == {"displayRequestDuration": True}
        assert (
            await client.get("/api/catalog-version/v0/schema.json")
        ).status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("mutate", [False, True])
async def test_openapi_dictionary_edits_are_version_local(mutate: bool) -> None:
    # given
    api = Rest()
    api.include(Module(CatalogVersion))
    app = api.asgi(Boot(api))
    app.swagger_ui_parameters = {"layout": "ParentLayout"}
    app.swagger_ui_init_oauth = {
        "additionalQueryStringParams": {"scope": "root"}
    }

    def customize() -> dict[str, object]:
        ui, oauth = app.swagger_ui_parameters, app.swagger_ui_init_oauth
        assert ui is not None and oauth is not None
        if mutate:
            ui["layout"] = "VersionLayout"
            oauth["additionalQueryStringParams"]["scope"] = "version"
        assert app.swagger_ui_parameters is ui
        assert app.swagger_ui_init_oauth is oauth
        return {"layout": ui["layout"]}

    app.openapi = customize

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = await client.get("/api/catalog-version/v0/openapi.json")
        parent_ui = app.swagger_ui_parameters.copy()
        parent_oauth = app.swagger_ui_init_oauth["additionalQueryStringParams"][
            "scope"
        ]
        app.swagger_ui_parameters = {"layout": "NextLayout"}
        page = await client.get("/api/catalog-version/v0/docs")

    # then
    assert parent_ui == {"layout": "ParentLayout"}
    assert parent_oauth == "root"
    assert schema.json()["layout"] == (
        "VersionLayout" if mutate else "ParentLayout"
    )
    assert ("VersionLayout" if mutate else "NextLayout") in page.text
