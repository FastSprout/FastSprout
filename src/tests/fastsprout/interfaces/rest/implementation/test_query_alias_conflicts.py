"""Conflicting query aliases must fail during route registration."""

from typing import Annotated

import pytest
from fastapi import Query
from pydantic import AliasChoices, AliasPath, Field

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.parametrize(
    "validation_alias",
    [
        AliasChoices("category", "price-limit"),
        AliasPath("price-limit", "category"),
        AliasChoices("category", AliasPath("price-limit", "category")),
    ],
)
async def test_query_schema_rejects_a_collision_with_a_validation_alias(
    validation_alias: AliasChoices | AliasPath,
) -> None:
    class FiltersSchema(BaseSchema):
        price_limit: int
        category: str = Field(validation_alias=validation_alias)

    @rest.query
    async def find_items(
        filters: Annotated[FiltersSchema, Query()],
    ) -> FiltersSchema:
        return filters

    class Catalog(Facade):
        find = find_items

    api = Rest()
    api.include(Module(Catalog))
    with pytest.raises(FastSproutError, match="price-limit"):
        async with TestRest(api.asgi(Boot(api))):
            pass


async def test_query_schema_keeps_a_distinct_validation_alias() -> None:
    class FiltersSchema(BaseSchema):
        price_limit: int
        category: str = Field(validation_alias=AliasChoices("category", "kind"))

    @rest.query
    async def find_items(
        filters: Annotated[FiltersSchema, Query()],
    ) -> FiltersSchema:
        return filters

    class Catalog(Facade):
        find = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/find?price-limit=3&category=books"
        )

    assert response.status_code == 200
    assert response.json()["category"] == "books"
