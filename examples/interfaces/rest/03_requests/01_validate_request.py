"""Validate a JSON request with a FastSprout schema and return a typed result.

Save this example as `quote_api.py` next to a `pyproject.toml` with a
`[project].version` in major version 0. Serve it with Gunicorn.

```bash
pip install 'fastsprout[rest,testing]'
gunicorn -k asgi --asgi-lifespan on quote_api:app
```

Swagger UI for `quote_api.py` is at `http://127.0.0.1:8000/api/quote-api/v0/docs`.
"""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, PositiveInt
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class QuoteRequestSchema(BaseSchema):
    quantity: PositiveInt


class QuoteSchema(BaseSchema):
    total: int


@rest.post()
async def quote(request: QuoteRequestSchema) -> QuoteSchema:
    return QuoteSchema(total=12 * request.quantity)


api = Rest()
api.include(Module.from_namespace(__name__))
app = api.asgi(Boot(api))


if __name__ == "__main__":

    async def main() -> None:
        async with TestRest(app) as client:
            quote = await client.post(
                "/api/01-validate-request/v0/quote", json={"quantity": 3}
            )
            quote.raise_for_status()
            print(quote.json())

            rejected = await client.post(
                "/api/01-validate-request/v0/quote", json={"quantity": 0}
            )
            assert rejected.status_code == 422
            print(rejected.status_code)

    asyncio.run(main())
