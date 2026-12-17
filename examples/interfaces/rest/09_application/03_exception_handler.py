"""Handle a domain error with a FastSprout exception handler."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import JSONResponse, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class OutOfStockError(FastSproutError):
    pass


@rest.query
async def stock() -> None:
    raise OutOfStockError()


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))

    @api.exception_handler(OutOfStockError)
    async def handle_out_of_stock(error: OutOfStockError) -> JSONResponse:
        return JSONResponse({"detail": "Out of stock"}, status_code=409)

    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/03-exception-handler/v0/stock")
        print(response.status_code, response.json())


if __name__ == "__main__":
    asyncio.run(main())
