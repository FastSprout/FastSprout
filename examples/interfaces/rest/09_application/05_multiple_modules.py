"""Serve two modules through one REST interface.

Each module keeps its own settings while Boot starts both for the same app.
"""

import asyncio

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

prefix = f"{__package__}." if __package__ else ""
api = Rest()
api.include(
    Module.from_namespace(f"{prefix}catalog"),
    Module.from_namespace(f"{prefix}orders"),
)
app = api.asgi(Boot(api))


async def main() -> None:
    async with TestRest(app) as client:
        for path in ("/api/catalog/v0/stock", "/api/orders/v0/pending"):
            response = await client.get(path)
            response.raise_for_status()
            print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
