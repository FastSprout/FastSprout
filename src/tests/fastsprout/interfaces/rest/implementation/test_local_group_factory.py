"""Expose a service returned by a locally defined factory."""

from typing import Annotated

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class ItemSchema(BaseSchema):
    name: str


@pytest.mark.parametrize("annotation", ["direct", "quoted", "annotated"])
async def test_local_group_factory_route(annotation: str) -> None:
    # given
    @rest
    class ItemsService:
        @rest.query
        async def read(self) -> ItemSchema:
            return ItemSchema(name="Notebook")

    def provide_items() -> "ItemsService":
        return ItemsService()

    if annotation == "quoted":
        provide_items.__annotations__["return"] = "'ItemsService'"
    elif annotation == "annotated":
        provide_items.__annotations__["return"] = Annotated[
            "ItemsService", "factory"
        ]

    @rest
    class OrdersService:
        items: ItemsService = Depends(provide_items)

    class Catalog(Facade):
        orders: OrdersService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/orders/items/read")

    # then
    assert response.status_code == 200
    assert response.json() == {"name": "Notebook"}
