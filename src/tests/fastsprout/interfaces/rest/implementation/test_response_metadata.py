"""Compare additional response metadata with native FastAPI."""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class Problem(BaseModel):
    detail: str


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [409, "4XX", "default"])
async def test_additional_response_model_and_headers_match_fastapi(
    status: int | str,
) -> None:
    # given
    responses: dict[int | str, dict[str, object]] = {
        status: {
            "model": Problem,
            "description": "Conflict",
            "headers": {"Retry-After": {"schema": {"type": "integer"}}},
            "content": {"application/json": {"example": {"detail": "busy"}}},
        }
    }

    async def read() -> str:
        return "ok"

    class Public(Facade):
        item = rest.get("/item", responses=responses)(read)

    native = FastAPI()
    native.add_api_route("/item", read, methods=["GET"], responses=responses)
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    expected = native.openapi()

    # then
    assert (
        schema["paths"]["/item"]["get"]["responses"][str(status)]
        == (expected["paths"]["/item"]["get"]["responses"][str(status)])
    )
    assert (
        schema["components"]["schemas"]["Problem"]
        == (expected["components"]["schemas"]["Problem"])
    )
