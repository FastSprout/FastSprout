from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI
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


@pytest.mark.asyncio
async def test_startup_slash_configuration_matches_native_fastapi() -> None:
    native = FastAPI()
    native.add_api_route("/health", lambda: "ok")
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def startup() -> None:
        native.router.redirect_slashes = False
        app.router.redirect_slashes = False

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as native_client,
    ):
        actual = await client.get(
            "/api/public/v0/health/", follow_redirects=False
        )
        expected = await native_client.get("/health/", follow_redirects=False)
    assert actual.status_code == expected.status_code == 404


@pytest.mark.asyncio
async def test_custom_serve_inherits_slash_configuration() -> None:
    async def serve(app: FastAPI) -> None:
        app.router.redirect_slashes = False
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get(
                "/api/public/v0/health/", follow_redirects=False
            )
        assert response.status_code == 404

    api = Rest(serve=serve)
    api.include(Module(Public))
    await Boot(api).run()


@pytest.mark.asyncio
async def test_versioned_app_keeps_distinct_slash_configuration() -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def startup() -> None:
        mounted = next(
            route for route in app.routes if isinstance(route, Mount)
        )
        assert isinstance(mounted.app, FastAPI)
        assert not hasattr(mounted.app.router, "missing_router_attribute")
        mounted.app.router.redirect_slashes = False

    app.router.add_event_handler("startup", startup)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get(
            "/api/public/v0/health/", follow_redirects=False
        )
    assert response.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("override", "parent", "expected"),
    [(None, True, 307), (False, True, 404), (True, False, 307)],
)
async def test_version_slash_configuration_survives_parent_changes(
    override: bool | None,
    parent: bool,
    expected: int,
) -> None:
    # given
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def startup() -> None:
        mounted = next(
            route for route in app.routes if isinstance(route, Mount)
        )
        assert isinstance(mounted.app, FastAPI)
        if override is not None:
            mounted.app.router.redirect_slashes = override
        app.router.redirect_slashes = False

    app.router.add_event_handler("startup", startup)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        app.router.redirect_slashes = parent
        response = await client.get(
            "/api/public/v0/health/", follow_redirects=False
        )

    # then
    assert response.status_code == expected


@pytest.mark.asyncio
async def test_slash_setting_changes_after_first_request_match_fastapi() -> (
    None
):
    # given
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    native.add_api_route("/health", lambda: "ok")
    actual: list[int] = []
    expected: list[int] = []

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        for value in (True, False, True):
            app.router.redirect_slashes = value
            native.router.redirect_slashes = value
            actual.append(
                (
                    await client.get(
                        "/api/public/v0/health/", follow_redirects=False
                    )
                ).status_code
            )
            expected.append(
                (
                    await reference.get("/health/", follow_redirects=False)
                ).status_code
            )

    # then
    assert expected == [307, 404, 307]
    assert actual == expected
