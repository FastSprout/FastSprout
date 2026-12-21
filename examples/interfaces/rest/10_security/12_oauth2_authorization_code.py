"""Declare an OAuth2 authorization-code security scheme.

The identity URLs and token are examples; validate tokens with your identity
provider.
"""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    HTTPException,
    OAuth2AuthorizationCodeBearer,
    Rest,
    Security,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

oauth2 = OAuth2AuthorizationCodeBearer(
    authorizationUrl="https://identity.example/authorize",
    tokenUrl="https://identity.example/token",
)


class AccountSchema(BaseSchema):
    name: str


def authorize(token: Annotated[str, Security(oauth2)]) -> None:
    if token != "demo-token":
        raise HTTPException(403)


@rest.get("/account", dependencies=[Depends(authorize)])
async def account() -> AccountSchema:
    return AccountSchema(name="account")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/12-oauth-2-authorization-code/v0/account",
            headers={"Authorization": "Bearer demo-token"},
        )
        response.raise_for_status()
        print(response.json())
        print(
            (
                await client.get(
                    "/api/12-oauth-2-authorization-code/v0/account"
                )
            ).status_code
        )


if __name__ == "__main__":
    asyncio.run(main())
