"""Compare native HTTP Digest and OpenID Connect security."""

from typing import Annotated

import fastapi.security as native_security
import pytest
from fastapi import FastAPI, Security
from httpx import ASGITransport, AsyncClient

import fastsprout.interfaces.rest as public_rest
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import (
    HTTPAuthorizationCredentials,
    HTTPDigest,
    OpenIdConnect,
    Rest,
    rest,
)
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class TokenSchema(BaseSchema):
    value: str | None


@pytest.mark.parametrize(
    "name",
    [
        "APIKeyCookie",
        "APIKeyHeader",
        "APIKeyQuery",
        "HTTPAuthorizationCredentials",
        "HTTPBasic",
        "HTTPBasicCredentials",
        "HTTPBearer",
        "HTTPDigest",
        "OAuth2",
        "OAuth2AuthorizationCodeBearer",
        "OAuth2PasswordBearer",
        "OAuth2PasswordRequestForm",
        "OAuth2PasswordRequestFormStrict",
        "OpenIdConnect",
        "SecurityScopes",
    ],
)
def test_public_security_exports_keep_fastapi_identity(name: str) -> None:
    # given
    native = getattr(native_security, name)

    # when
    exported = getattr(public_rest, name)

    # then
    assert exported is native


@pytest.mark.parametrize("auto_error", [True, False])
@pytest.mark.parametrize("openid", [True, False])
async def test_security_schemes_match_fastapi(
    auto_error: bool, openid: bool
) -> None:
    # given
    scheme = (
        OpenIdConnect(
            openIdConnectUrl="https://example.com/.well-known/openid-configuration",
            auto_error=auto_error,
        )
        if openid
        else HTTPDigest(auto_error=auto_error)
    )

    async def token(
        credentials: Annotated[
            HTTPAuthorizationCredentials | str | None, Security(scheme)
        ],
    ) -> TokenSchema:
        value = (
            f"{credentials.scheme} {credentials.credentials}"
            if isinstance(credentials, HTTPAuthorizationCredentials)
            else credentials
        )
        return TokenSchema(value=value)

    native = FastAPI()
    native.add_api_route("/token", token, methods=["GET"])
    exposed = rest.get("/token")(token)

    class Catalog(Facade):
        account = staticmethod(exposed)

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with (
        TestRest(api.asgi(Boot(api))) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as native_client,
    ):
        for authorization in (
            None,
            "",
            "Bearer token",
            "Digest token",
            "Digest",
        ):
            headers = (
                {}
                if authorization is None
                else {"Authorization": authorization}
            )
            response = await client.get(
                "/api/catalog/v0/token", headers=headers
            )
            expected = await native_client.get("/token", headers=headers)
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
        schema["paths"]["/token"]["get"]["security"]
        == native_schema["paths"]["/token"]["get"]["security"]
    )
