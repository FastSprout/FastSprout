from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class HealthSchema(BaseSchema):
    ready: bool


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("prefix", "base"),
    [
        ("/api", "/api/public/v0"),
        ("/catalog/", "/catalog/public/v0"),
        ("", "/public/v0"),
    ],
)
async def test_asgi_lifespan_opens_modules_and_removes_routes_on_exit(
    prefix: str, base: str
) -> None:
    # given
    active = False

    async def resource() -> AsyncIterator[bool]:
        nonlocal active
        active = True
        try:
            yield True
        finally:
            active = False

    @rest
    class HealthService:
        def __init__(self, ready: bool = Depends(resource)) -> None:
            self.ready = ready

        @rest.query
        async def read(self) -> HealthSchema:
            return HealthSchema(ready=self.ready and active)

    class Public(Facade):
        health: HealthService

    api = Rest(prefix=prefix)
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        async with app.router.lifespan_context(app):
            during = await client.get(f"{base}/health")
            docs = await client.get(f"{base}/docs")
            schema = await client.get(f"{base}/openapi.json")
        after = await client.get(f"{base}/health")

    # then
    assert during.status_code == 200 and during.json() == {"ready": True}
    assert docs.status_code == 200 and f"{base}/openapi.json" in docs.text
    assert (
        schema.status_code == 200 and {"url": base} in schema.json()["servers"]
    )
    assert after.status_code == 404
    assert not active


def test_rest_rejects_a_relative_prefix() -> None:
    # given
    prefix = "catalog"

    # when
    with pytest.raises(
        FastSproutError, match="prefix must start with"
    ) as error:
        Rest(prefix=prefix)

    # then
    assert error.type is FastSproutError


@pytest.mark.asyncio
async def test_asgi_lifespan_rejects_an_unrelated_boot() -> None:
    # given
    api = Rest()
    app = api.asgi(Boot(Rest()))

    # when
    with pytest.raises(FastSproutError, match="needs its own Boot") as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert not app.routes
    assert error.type is FastSproutError


@pytest.mark.asyncio
async def test_user_route_added_during_lifespan_survives_restart() -> None:
    # given
    api = Rest()
    app = api.asgi(Boot(api))

    # when
    async with app.router.lifespan_context(app):

        @app.get("/custom")
        async def custom() -> bool:
            return True

    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/custom")

    # then
    assert response.status_code == 200 and response.json() is True
