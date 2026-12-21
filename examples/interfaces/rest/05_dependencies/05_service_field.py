"""Share a dependency across the actions of a service."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class GreetingSchema(BaseSchema):
    message: str


def current_user() -> str:
    return "Ada"


@rest
class GreetingService:
    user = Depends(current_user)

    @rest.query
    async def greet(self) -> GreetingSchema:
        return GreetingSchema(message=f"Hello, {self.user}!")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/05-service-field/v0/greeting")
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
