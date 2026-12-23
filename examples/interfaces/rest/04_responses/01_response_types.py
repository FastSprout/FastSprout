"""Return typed data or a custom FastAPI response from one action.

OpenAPI describes the typed data. Use the `responses` option to document
additional media types returned by custom responses.
"""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import (
    PlainTextResponseSchema,
    Query,
    Rest,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class QuoteSchema(BaseSchema):
    total: int


class QuoteQuerySchema(BaseSchema):
    text: bool = False


@rest.query
async def quote(
    query: Annotated[QuoteQuerySchema, Query()],
) -> QuoteSchema | PlainTextResponseSchema:
    if query.text:
        return PlainTextResponseSchema("36")
    return QuoteSchema(total=36)


api = Rest()
api.include(Module.from_namespace(__name__))
app = api.asgi(Boot(api))


if __name__ == "__main__":

    async def main() -> None:
        async with TestRest(app) as client:
            data = await client.get("/api/01-response-types/v0/quote")
            data.raise_for_status()
            print(data.json())
            text = await client.get("/api/01-response-types/v0/quote?text=true")
            text.raise_for_status()
            print(text.text)

    asyncio.run(main())
