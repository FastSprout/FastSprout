"""Protect an action with HTTP Basic authentication."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    HTTPBasic,
    HTTPBasicCredentials,
    HTTPException,
    Rest,
    Security,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

basic = HTTPBasic()


class ProfileSchema(BaseSchema):
    username: str


def authorize(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
) -> None:
    if credentials.username != "reader" or credentials.password != "demo":
        raise HTTPException(403)


@rest.get("/profile", dependencies=[Depends(authorize)])
async def profile() -> ProfileSchema:
    return ProfileSchema(username="reader")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/07-basic/v0/profile", auth=("reader", "demo")
        )
        response.raise_for_status()
        print(response.json())
        response = await client.get("/api/07-basic/v0/profile")
        print(response.status_code)


if __name__ == "__main__":
    asyncio.run(main())
