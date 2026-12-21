"""Read an explicitly embedded request body."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Body, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class GreetingRequestSchema(BaseSchema):
    name: str


class GreetingSchema(BaseSchema):
    message: str


@rest.post("/greeting")
async def greet(
    request: Annotated[GreetingRequestSchema, Body(embed=True)],
) -> GreetingSchema:
    return GreetingSchema(message=f"Hello, {request.name}!")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/07-body/v0/greeting", json={"request": {"name": "Ada"}}
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
