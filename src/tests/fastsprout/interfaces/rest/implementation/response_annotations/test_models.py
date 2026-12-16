from collections.abc import Awaitable, Callable
from typing import Annotated, cast

import pytest
from fastapi.responses import Response
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_response_or_optional_model_preserves_validation_metadata() -> (
    None
):
    class Item(BaseModel):
        value: int

    @rest.query
    async def exposed_value(
        empty: bool = False,
    ) -> Annotated[Response | Item | None, Field(description="Result")]:
        return None if empty else Item(value=3)

    class Public(Facade):
        value: Callable[
            ...,
            Awaitable[
                Annotated[Response | Item | None, Field(description="Result")]
            ],
        ] = exposed_value

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        data = await client.get("/api/public/v0/value")
        empty = await client.get(
            "/api/public/v0/value", params={"empty": "true"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert data.json() == {"value": 3}
    assert empty.json() is None
    result = schema["paths"]["/value"]["get"]["responses"]["200"]["content"]
    assert result["application/json"]["schema"]["description"] == "Result"


@pytest.mark.asyncio
async def test_response_or_model_validates_data_returned_by_action() -> None:
    class Item(BaseModel):
        value: int

    @rest.query
    async def exposed_value(invalid: bool = False) -> Response | Item:
        value = "bad" if invalid else "3"
        return cast(Item, {"value": value})

    class Public(Facade):
        value: Callable[..., Awaitable[Response | Item]] = exposed_value

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        valid = await client.get("/api/public/v0/value")
        invalid = await client.get(
            "/api/public/v0/value", params={"invalid": "true"}
        )
    assert valid.json() == {"value": 3}
    assert invalid.status_code == 500
