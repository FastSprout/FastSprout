"""Require an OAuth2 bearer token and declare its scope.

Validate tokens and granted scopes with your identity provider; this example
uses a demo token.
"""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import (
    HTTPException,
    OAuth2PasswordBearer,
    Rest,
    Security,
    SecurityScopes,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

oauth2 = OAuth2PasswordBearer(
    tokenUrl="token", scopes={"read": "Read accounts"}
)


class AccountSchema(BaseSchema):
    name: str


def authorize(
    scopes: SecurityScopes, token: Annotated[str, Security(oauth2)]
) -> None:
    if token != "demo-token" or "read" not in scopes.scopes:
        raise HTTPException(403)


@rest.get("/account", dependencies=[Security(authorize, scopes=["read"])])
async def account() -> AccountSchema:
    return AccountSchema(name="account")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/11-oauth-2-password/v0/account",
            headers={"Authorization": "Bearer demo-token"},
        )
        response.raise_for_status()
        print(response.json())
        print(
            (
                await client.get("/api/11-oauth-2-password/v0/account")
            ).status_code
        )


if __name__ == "__main__":
    asyncio.run(main())
