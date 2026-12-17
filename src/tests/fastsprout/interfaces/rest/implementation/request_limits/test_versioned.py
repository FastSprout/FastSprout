from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Body, FastAPI, Form
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_versioned_router_preserves_configured_body_limit() -> None:
    @rest.query
    async def exposed_item() -> int:
        return 1

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    vars(app.router)["max_body_size"] = 128
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        mounted = next(
            route.app for route in app.routes if isinstance(route, Mount)
        )
        assert isinstance(mounted, FastAPI)
        assert vars(mounted.router)["max_body_size"] == 128
        assert (await client.get("/api/public/v0/item")).json() == 1


@pytest.mark.asyncio
@pytest.mark.skipif(
    not hasattr(FastAPI().router, "form_limits"), reason="FastAPI form limits"
)
async def test_versioned_route_inherits_fastapi_form_limits() -> None:
    async def accept(
        first: Annotated[str, Form()], second: Annotated[str, Form()]
    ) -> dict[str, str]:
        return {"first": first, "second": second}

    class Public(Facade):
        submit = rest.post("/submit")(accept)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    vars(app.router)["form_limits"] = {"max_fields": 1}
    native = FastAPI(form_limits={"max_fields": 1})
    native.post("/submit")(accept)
    files = [("first", (None, "one")), ("second", (None, "two"))]

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        response = await client.post("/api/public/v0/submit", files=files)
        expected = await reference.post("/submit", files=files)

    assert expected.status_code == 400
    assert response.status_code == expected.status_code
    assert response.json() == expected.json()


@pytest.mark.asyncio
@pytest.mark.skipif(
    not hasattr(FastAPI(), "max_body_size"), reason="FastAPI body limits"
)
@pytest.mark.parametrize("scope", ["application", "router"])
async def test_versioned_route_inherits_fastapi_body_limit(scope: str) -> None:
    async def accept(payload: Annotated[str, Body()]) -> str:
        return payload

    class Public(Facade):
        submit = rest.post("/submit")(accept)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    if scope == "application":
        app.max_body_size = native.max_body_size = 8
    else:
        vars(app.router)["max_body_size"] = vars(native.router)[
            "max_body_size"
        ] = 8
    native.post("/submit")(accept)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        response = await client.post("/api/public/v0/submit", json="too large")
        expected = await reference.post("/submit", json="too large")

    assert expected.status_code == 413
    assert response.status_code == expected.status_code
    assert response.text == expected.text
