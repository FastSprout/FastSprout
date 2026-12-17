"""Check HTTP request validation with pytest, without starting Gunicorn."""

from typing import AsyncIterator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Field
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.core import given, then, when
from fastsprout.testing.interfaces import RestClient, RestResponse, TestRest


class QuoteRequestSchema(BaseSchema):
    quantity: Field[int] = Field(gt=0)


class QuoteSchema(BaseSchema):
    total: int


@rest.post()
async def quote(request: QuoteRequestSchema) -> QuoteSchema:
    return QuoteSchema(total=request.quantity * 12)


@given("a pricing API with its module active")
async def client() -> AsyncIterator[RestClient]:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as session:
        yield session


@when("the client sends valid and invalid quantities")
async def quotes(client: RestClient) -> tuple[RestResponse, RestResponse]:
    accepted = await client.post("/api/01-rest/v0/quote", json={"quantity": 3})
    rejected = await client.post("/api/01-rest/v0/quote", json={"quantity": 0})
    return accepted, rejected


@then("the API returns the price and rejects the invalid request")
def test_quote(quotes: tuple[RestResponse, RestResponse]) -> None:
    accepted, rejected = quotes
    assert accepted.status_code == 200 and accepted.json() == {"total": 36}
    assert rejected.status_code == 422
