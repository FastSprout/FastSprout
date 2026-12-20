"""Cookie schemas retain FastAPI's validation and aliases."""

from typing import Annotated

import pytest
from fastapi import Cookie
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Field
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class CookieSchema(BaseSchema):
    session_token: Field[str] = Field(alias="session-token", min_length=3)
    user_id: int


@pytest.mark.parametrize(
    ("cookie", "status"),
    [
        ("session-token=abc; userId=42", 200),
        ("session-token=abc; user_id=42", 200),
        ("session-token=a; userId=42", 422),
        ("session-token=abc", 422),
    ],
)
async def test_cookie_schema_matches_native_fastapi(
    cookie: str, status: int
) -> None:
    # given
    async def read(data: Annotated[CookieSchema, Cookie()]) -> CookieSchema:
        return data

    class Public(Facade):
        cookies = staticmethod(rest.get("/cookies")(read))

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.get("/native")(read)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        native = await client.get("/native", headers={"Cookie": cookie})
        generated = await client.get(
            "/api/public/v0/cookies", headers={"Cookie": cookie}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert generated.status_code == native.status_code == status
    assert generated.json() == native.json()
    assert (
        schema["paths"]["/cookies"]["get"]["parameters"]
        == app.openapi()["paths"]["/native"]["get"]["parameters"]
    )
