from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Depends, HTTPException, Query
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import Depends as ActionDepends
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


async def local_user() -> str:
    return "local"


async def require_user() -> str:
    raise HTTPException(403)


@pytest.mark.asyncio
async def test_last_fastapi_dependency_is_not_hidden_by_action_dependency() -> (
    None
):
    @rest.query
    async def exposed_user(
        user: Annotated[str, ActionDepends(local_user), Depends(require_user)],
    ) -> str:
        return user

    class Public(Facade):
        user: Callable[..., Awaitable[str]] = exposed_user

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/user")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_last_query_marker_is_not_hidden_by_action_dependency() -> None:
    @rest.query
    async def exposed_user(
        user: Annotated[str, ActionDepends(local_user), Query(min_length=3)],
    ) -> str:
        return user

    class Public(Facade):
        user: Callable[..., Awaitable[str]] = exposed_user

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        missing = await client.get("/api/public/v0/user")
        response = await client.get(
            "/api/public/v0/user", params={"user": "alice"}
        )
    assert missing.status_code == 422
    assert response.json() == "alice"


@pytest.mark.asyncio
async def test_last_action_dependency_overrides_fastapi_marker() -> None:
    @rest.query
    async def exposed_user(
        user: Annotated[str, Depends(require_user), ActionDepends(local_user)],
    ) -> str:
        return user

    class Public(Facade):
        user: Callable[..., Awaitable[str]] = exposed_user

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/user")
    assert response.json() == "local"


@pytest.mark.asyncio
async def test_conflicting_default_does_not_hide_fastapi_dependency() -> None:
    @rest.query
    async def exposed_user(
        user: Annotated[str, Depends(require_user)] = ActionDepends(local_user),
    ) -> str:
        return user

    class Public(Facade):
        user: Callable[..., Awaitable[str]] = exposed_user

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    with pytest.raises(FastSproutError, match="dependency"):
        async with app.router.lifespan_context(app):
            pass


@pytest.mark.asyncio
async def test_conflicting_query_default_is_rejected() -> None:
    @rest.query
    async def exposed_user(
        user: Annotated[str, ActionDepends(local_user)] = Query(),
    ) -> str:
        return user

    class Public(Facade):
        user: Callable[..., Awaitable[str]] = exposed_user

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    with pytest.raises(FastSproutError, match="field default"):
        async with app.router.lifespan_context(app):
            pass
