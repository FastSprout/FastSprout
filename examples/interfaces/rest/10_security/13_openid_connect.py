"""Read an OpenID Connect authorization header.

Validate tokens with your identity provider; this example accepts a demo token.
"""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    HTTPException,
    OpenIdConnect,
    Rest,
    Security,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

openid = OpenIdConnect(
    openIdConnectUrl="https://identity.example/.well-known/openid-configuration"
)


class AccountSchema(BaseSchema):
    name: str


def authorize(header: Annotated[str, Security(openid)]) -> None:
    if header != "Bearer demo-token":
        raise HTTPException(403)


@rest.get("/account", dependencies=[Depends(authorize)])
async def account() -> AccountSchema:
    return AccountSchema(name="account")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/13-openid-connect/v0/account",
            headers={"Authorization": "Bearer demo-token"},
        )
        response.raise_for_status()
        print(response.json())
        print(
            (await client.get("/api/13-openid-connect/v0/account")).status_code
        )


if __name__ == "__main__":
    asyncio.run(main())
