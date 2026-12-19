"""Compare HTTP Basic security with FastAPI."""

from typing import Annotated

import pytest
from fastapi import FastAPI, Security
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class ProfileSchema(BaseSchema):
    username: str | None


@pytest.mark.parametrize("auto_error", [True, False])
async def test_http_basic_matches_fastapi(auto_error: bool) -> None:
    # given
    basic = HTTPBasic(auto_error=auto_error)

    async def credentials_profile(
        credentials: Annotated[HTTPBasicCredentials | None, Security(basic)],
    ) -> ProfileSchema:
        return ProfileSchema(
            username=None if credentials is None else credentials.username
        )

    async def profile(
        value: Annotated[ProfileSchema, Security(credentials_profile)],
    ) -> ProfileSchema:
        return value

    native = FastAPI()
    native.add_api_route("/profile", profile, methods=["GET"])
    exposed = rest.get("/profile")(profile)

    class CatalogFacade(Facade):
        account = staticmethod(exposed)

    api = Rest()
    api.include(Module(CatalogFacade))
    app = api.asgi(Boot(api))

    # when
    async with (
        TestRest(app) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as native_client,
    ):
        for authorization in (
            None,
            "Bearer token",
            "Basic !!!",
            "Basic YWxpY2U6c2VjcmV0",
        ):
            headers = (
                {}
                if authorization is None
                else {"Authorization": authorization}
            )
            response = await client.get(
                "/api/catalog/v0/profile", headers=headers
            )
            expected = await native_client.get("/profile", headers=headers)
            assert response.status_code == expected.status_code
            assert response.json() == expected.json()
            assert response.headers.get(
                "www-authenticate"
            ) == expected.headers.get("www-authenticate")
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()
        native_schema = (await native_client.get("/openapi.json")).json()

    # then
    assert (
        schema["components"]["securitySchemes"]
        == native_schema["components"]["securitySchemes"]
    )
    assert (
        schema["paths"]["/profile"]["get"]["security"]
        == native_schema["paths"]["/profile"]["get"]["security"]
    )
