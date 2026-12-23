"""A group query is inherited by its methods unless explicitly overridden."""

from typing import Annotated

import pytest
from fastapi import Depends, HTTPException, Request

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Query, Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


async def test_group_query_and_method_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    class PriceRequestSchema(BaseSchema):
        quantity: int

    class PriceSchema(BaseSchema):
        amount: int

    @rest.query
    class PricesService:
        @action
        async def calculate(
            self, request: Annotated[PriceRequestSchema, Query()]
        ) -> PriceSchema:
            return PriceSchema(amount=request.quantity * 12)

        @rest.post()
        async def update(self, request: PriceRequestSchema) -> PriceSchema:
            return PriceSchema(amount=request.quantity)

    class Catalog(Facade):
        prices: PricesService

    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0",
    )
    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        schema = (await client.get("/api/catalog/v1/openapi.json")).json()
        query = await client.get("/api/catalog/v1/prices/calculate?quantity=3")
        update = await client.post(
            "/api/catalog/v1/prices/update", json={"quantity": 3}
        )
        wrong_method = await client.get("/api/catalog/v1/prices/update")

    # then
    operation = schema["paths"]["/prices/calculate"]["get"]
    assert "requestBody" not in operation
    assert operation["parameters"][0]["name"] == "quantity"
    assert query.status_code == 200 and query.json() == {"amount": 36}
    assert update.status_code == 200 and update.json() == {"amount": 3}
    assert wrong_method.status_code == 405


async def require_request_id(request: Request) -> None:
    if not request.headers.get("x-request-id"):
        raise HTTPException(400)


async def require_token(request: Request) -> None:
    if not request.headers.get("x-token"):
        raise HTTPException(403)


class ItemsResultSchema(BaseSchema):
    value: int


async def test_service_request_dependency_runs_for_each_action() -> None:
    # given

    @rest
    class ItemsService:
        require_request_id: None = Depends(require_request_id)

        @rest.query(dependencies=[Depends(require_token)])
        async def names(self) -> ItemsResultSchema:
            return ItemsResultSchema(value=1)

        @rest.query
        async def count(self) -> ItemsResultSchema:
            return ItemsResultSchema(value=1)

    class Catalog(Facade):
        items: ItemsService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        missing_id = await client.get("/api/catalog/v0/items/names")
        missing_token = await client.get(
            "/api/catalog/v0/items/names", headers={"x-request-id": "1"}
        )
        accepted = await client.get(
            "/api/catalog/v0/items/names",
            headers={"x-request-id": "1", "x-token": "ok"},
        )
        other = await client.get("/api/catalog/v0/items/count")

    # then
    assert missing_id.status_code == 400
    assert missing_token.status_code == 403
    assert accepted.json() == {"value": 1}
    assert other.status_code == 400
