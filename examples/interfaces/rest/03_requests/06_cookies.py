"""Read and validate request cookies."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Cookie, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class SessionSchema(BaseSchema):
    token: str


@rest.query
async def session(
    cookies: Annotated[SessionSchema, Cookie()],
) -> SessionSchema:
    return cookies


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/06-cookies/v0/session", headers={"Cookie": "token=123"}
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
