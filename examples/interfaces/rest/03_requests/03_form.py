"""Accept form fields with FastAPI validation."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Field
from fastsprout.interfaces.rest import Form, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class GreetingRequestSchema(BaseSchema):
    name: Field[str] = Field(min_length=1)


class GreetingSchema(BaseSchema):
    message: str


@rest.post("/greeting")
async def greet(
    request: Annotated[GreetingRequestSchema, Form()],
) -> GreetingSchema:
    return GreetingSchema(message=f"Hello, {request.name}!")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/03-form/v0/greeting", data={"name": "Ada"}
        )
        response.raise_for_status()
        print(response.json())
        invalid = await client.post(
            "/api/03-form/v0/greeting", data={"name": ""}
        )
        assert invalid.status_code == 422


if __name__ == "__main__":
    asyncio.run(main())
