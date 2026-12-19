"""Exercise bulk upserts through generated REST routes."""

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import uuid4
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest

from .test_crud import ItemEntity, configure
from .test_datas_declaration import ProductEntity


async def test_bulk_upsert_creates_and_replaces_records() -> None:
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
            base, json={"name": "Book", "price": 12, "description": None}
        )
        new_id = str(uuid4())

        # when
        response = await client.post(
            f"{base}/bulk/upsert",
            json=[
                {
                    "id": created.json()["id"],
                    "name": "Updated",
                    "price": 15,
                    "description": None,
                },
                {"id": new_id, "name": "Pen", "price": 3, "description": None},
                {"name": "Paper", "price": 5, "description": None},
            ],
        )
        invalid = await client.post(
            f"{base}/bulk/upsert", json=[{"name": "Bad", "price": None}]
        )
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()
        listing = await client.get(base)

        # then
        assert response.status_code == 200
        assert [item["name"] for item in response.json()] == [
            "Updated",
            "Pen",
            "Paper",
        ]
        assert response.json()[1]["id"] == new_id
        assert listing.json()["total"] == 3
        assert invalid.status_code == 422
        assert "post" in schema["paths"]["/products/bulk/upsert"]


async def test_bulk_upsert_rejects_internal_fields() -> None:
    # given
    @rest
    class ItemsService(DataS[ItemEntity]): ...

    class Catalog(Facade):
        items: ItemsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))
    async with TestSQLite(ItemEntity), TestRest(api.asgi(Boot(api))) as client:
        # when
        response = await client.post(
            "/api/catalog/v0/items/bulk/upsert",
            json=[{"name": "Book", "secret": "exposed"}],
        )

        # then
        assert response.status_code == 422
