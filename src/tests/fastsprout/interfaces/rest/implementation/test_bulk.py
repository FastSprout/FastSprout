"""Exercise generated bulk CRUD routes."""

import pytest

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.data import DataR
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest

from .test_crud import configure
from .test_crud_join import (
    ConfiguredPublicationsService,
    PublicationEntity,
    PublisherEntity,
)
from .test_datas_declaration import ProductEntity


class ResultSchema(BaseSchema):
    value: str


async def test_bulk_create_uses_configured_chunk_size() -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(chunk_size=2)

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))
    products = [
        {"name": name, "price": price, "description": None}
        for name, price in (("Book", 12), ("Pen", 3), ("Paper", 5))
    ]

    # when
    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        created = await client.post(f"{base}/bulk", json=products)
        invalid = await client.post(f"{base}/bulk", json=[{"price": None}])
        listing = await client.get(base)
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

        # then
        assert created.status_code == 201
        assert [item["name"] for item in created.json()] == [
            "Book",
            "Pen",
            "Paper",
        ]
        assert listing.json()["total"] == 3
        assert invalid.status_code == 422
        assert "post" in schema["paths"]["/products/bulk"]


async def test_bulk_create_can_be_disabled() -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(operations=frozenset({"create", "get"}))

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

        # then
        assert "/products/bulk" not in schema["paths"]


async def test_bulk_delete_uses_identifiers_and_preserves_other_records() -> (
    None
):
    # given
    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(chunk_size=2)

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        created = await client.post(
            f"{base}/bulk",
            json=[
                {"name": name, "price": 1, "description": None}
                for name in ("A", "B", "C")
            ],
        )
        identifiers = [item["id"] for item in created.json()]

        # when
        deleted = await client.request(
            "DELETE", f"{base}/bulk", json=identifiers[:2]
        )
        invalid = await client.request("DELETE", f"{base}/bulk", json=["bad"])
        listing = await client.get(base)
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

        # then
        assert deleted.status_code == 200
        assert deleted.json() == 2
        assert invalid.status_code == 422
        assert [item["name"] for item in listing.json()["items"]] == ["C"]
        assert "delete" in schema["paths"]["/products/bulk"]


async def test_bulk_create_includes_configured_joins() -> None:
    # given
    @rest
    class BooksService(ConfiguredPublicationsService): ...

    class Catalog(Facade):
        books: BooksService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with TestSQLite(PublisherEntity, PublicationEntity):
        async with DataR() as datar:
            publisher = await DataS(PublisherEntity).create(
                PublisherEntity(name="Press"), datar=datar
            )
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.post(
                "/api/catalog/v0/books/bulk",
                json=[
                    {"title": "Book", "publisher_id": str(publisher.id)},
                    {"title": "Other", "publisher_id": str(publisher.id)},
                ],
            )

            # then
            assert response.status_code == 201
            assert [item["publisher"]["name"] for item in response.json()] == [
                "Press",
                "Press",
            ]


@pytest.mark.parametrize("route", ["/products/bulk"])
async def test_bulk_route_conflict_is_reported(route: str) -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]):
        @rest.post(route)
        async def duplicate(self, request: ResultSchema) -> ResultSchema:
            return request

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    with pytest.raises(FastSproutError) as failure:
        async with TestSQLite(ProductEntity), TestRest(api.asgi(Boot(api))):
            pass

    # then
    assert "Duplicate REST" in str(failure.value)
