from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient
from starlette.datastructures import State
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_replacing_application_extra_is_visible_to_actions() -> None:
    # given
    @rest.query
    async def exposed_detail(request: Request) -> str:
        return (
            request.app.extra["name"]
            if hasattr(request.app, "extra")
            else "missing"
        )

    class Public(Facade):
        detail: Callable[..., Awaitable[str]] = exposed_detail

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.extra = {"name": "initial"}

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        initial = await client.get("/api/public/v0/detail")
        app.extra = {"name": "replacement"}
        replaced = await client.get("/api/public/v0/detail")
        del app.extra
        deleted = await client.get("/api/public/v0/detail")

    # then
    assert (initial.json(), replaced.json(), deleted.json()) == (
        "initial",
        "replacement",
        "missing",
    )


@pytest.mark.asyncio
async def test_versioned_app_can_override_and_delete_extra() -> None:
    # given
    @rest.query
    async def exposed_detail(request: Request) -> str:
        return (
            request.app.extra["name"]
            if hasattr(request.app, "extra")
            else "missing"
        )

    class Public(Facade):
        detail: Callable[..., Awaitable[str]] = exposed_detail

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.extra = {"name": "parent"}

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        mount = next(route for route in app.routes if isinstance(route, Mount))
        assert isinstance(mount.app, FastAPI)
        mount.app.extra = {"name": "version"}
        app.extra = {"name": "replacement"}
        version = await client.get("/api/public/v0/detail")
        del mount.app.extra
        deleted = await client.get("/api/public/v0/detail")
        with pytest.raises(AttributeError) as error:
            del mount.app.extra
        assert isinstance(error.value, FastSproutError)

    # then
    assert version.json() == "version"
    assert deleted.json() == "missing"
    assert app.extra == {"name": "replacement"}


@pytest.mark.asyncio
@pytest.mark.parametrize("override", [False, True])
@pytest.mark.parametrize(
    ("name", "root_setting", "version_setting"),
    [
        ("extra", {"name": "parent"}, {"name": "version"}),
        ("state", State({"name": "parent"}), State({"name": "version"})),
    ],
)
async def test_custom_openapi_deletes_setting_only_for_the_version(
    name: str,
    root_setting: object,
    version_setting: object,
    override: bool,
) -> None:
    # given
    @rest.query
    async def exposed_detail(request: Request) -> bool:
        return hasattr(request.app, name)

    class Public(Facade):
        detail: Callable[..., Awaitable[bool]] = exposed_detail

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    setattr(app, name, root_setting)

    def schema() -> dict[str, object]:
        result = FastAPI.openapi(app)
        delattr(app, name)
        result["x-has-setting"] = hasattr(app, name)
        return result

    app.openapi = schema

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        mount = next(route for route in app.routes if isinstance(route, Mount))
        version = mount.app
        assert isinstance(version, FastAPI)
        if override:
            setattr(version, name, version_setting)
        document = await client.get("/api/public/v0/openapi.json")
        detail = await client.get("/api/public/v0/detail")

    # then
    assert document.json()["x-has-setting"] is False
    assert detail.json() is False
    assert getattr(app, name) is root_setting
