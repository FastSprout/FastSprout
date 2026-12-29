"""Exercise bulk updates through generated REST routes."""

import pytest

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestREST

from .test_crud import ItemEntity, configure
from .test_datas_declaration import (
    ProductEntity,
    RenameProductChoicesSchema,
    RenameProductPathSchema,
    RenameProductSchema,
    RenameProductValidationSchema,
)


async def test_bulk_put_updates_only_submitted_fields() -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(chunk_size=2)

    class Catalog(Facade):
        products: ProductsService

    api = REST()
    api.include(Module(Catalog, configure=configure))

    async with (
        TestSQLite(ProductEntity),
        TestREST(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        created = await client.post(
            f"{base}/bulk",
            json=[
                {"name": name, "price": 1, "description": None}
                for name in ("A", "B")
            ],
        )
        first, second = created.json()

        # when
        updated = await client.put(
            f"{base}/bulk",
            json=[
                {"id": first["id"], "price": 15, "description": "new"},
                {"id": second["id"], "name": "Updated"},
            ],
        )
        missing_id = await client.put(f"{base}/bulk", json=[{"price": 3}])
        invalid = await client.put(
            f"{base}/bulk", json=[{"id": first["id"], "price": None}]
        )
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

        # then
        assert updated.status_code == 200
        assert [(item["name"], item["price"]) for item in updated.json()] == [
            ("A", 15),
            ("Updated", 1),
        ]
        assert updated.json()[0]["description"] == "new"
        assert missing_id.status_code == invalid.status_code == 422
        assert "put" in schema["paths"]["/products/bulk"]


@pytest.mark.parametrize(
    ("update_schema", "valid"),
    [
        (RenameProductSchema, {"label": "Book"}),
        (RenameProductValidationSchema, {"label": "Book"}),
        (RenameProductChoicesSchema, {"product-name": "Book"}),
        (RenameProductPathSchema, {"data": {"label": "Book"}}),
    ],
)
async def test_bulk_put_preserves_configured_aliases(
    update_schema: type[BaseSchema], valid: dict[str, str | dict[str, str]]
) -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(update_schema=update_schema)

    class Catalog(Facade):
        products: ProductsService

    api = REST()
    api.include(Module(Catalog, configure=configure))
    async with (
        TestSQLite(ProductEntity),
        TestREST(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        created = await client.post(
            base, json={"name": "A", "price": 1, "description": None}
        )

        # when
        updated = await client.put(
            f"{base}/bulk", json=[{"id": created.json()["id"], **valid}]
        )

        # then
        assert updated.status_code == 200
        assert updated.json()[0]["name"] == "Book"
        assert updated.json()[0]["price"] == 1


async def test_bulk_put_preserves_entity_validation() -> None:
    # given
    @rest
    class ItemsService(DataS[ItemEntity]): ...

    class Catalog(Facade):
        items: ItemsService

    api = REST()
    api.include(Module(Catalog, configure=configure))
    async with TestSQLite(ItemEntity), TestREST(api.asgi(Boot(api))) as client:
        base = "/api/catalog/v0/items"
        created = await client.post(base, json={"name": "Book"})

        # when
        updated = await client.put(
            f"{base}/bulk",
            json=[{"id": created.json()["id"], "name": "Reserved"}],
        )

        # then
        assert updated.status_code == 422
        assert (await client.get(f"{base}/{created.json()['id']}")).json()[
            "name"
        ] == "Book"
