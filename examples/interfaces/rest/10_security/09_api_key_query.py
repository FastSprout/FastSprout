"""Require an API key from a query parameter."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    APIKeyQuery,
    HTTPException,
    Rest,
    Security,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

api_key = APIKeyQuery(name="api-key")


class AccountSchema(BaseSchema):
    name: str


def authorize(key: Annotated[str, Security(api_key)]) -> None:
    if key != "demo-key":
        raise HTTPException(403)


@rest.get("/account", dependencies=[Depends(authorize)])
async def account() -> AccountSchema:
    return AccountSchema(name="account")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/09-api-key-query/v0/account", params={"api-key": "demo-key"}
        )
        response.raise_for_status()
        print(response.json())
        print(
            (await client.get("/api/09-api-key-query/v0/account")).status_code
        )


if __name__ == "__main__":
    asyncio.run(main())
