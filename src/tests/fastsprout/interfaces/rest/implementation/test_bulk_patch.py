"""Exercise bulk patches through generated REST routes."""

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestREST

from .test_crud import configure
from .test_datas_declaration import ProductEntity, RenameProductSchema


async def test_bulk_patch_preserves_unmodified_fields() -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]): ...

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
            base, json={"name": "Book", "price": 12, "description": None}
        )

        # when
        response = await client.patch(
            f"{base}/bulk", json=[{"id": created.json()["id"], "price": 15}]
        )
        invalid = await client.patch(f"{base}/bulk", json=[{"price": 15}])
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

        # then
        assert response.status_code == 200
        assert response.json()[0]["name"] == "Book"
        assert response.json()[0]["price"] == 15
        assert invalid.status_code == 422
        assert "patch" in schema["paths"]["/products/bulk"]


async def test_bulk_patch_uses_configured_patch_schema() -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(patch_schema=RenameProductSchema)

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
            base, json={"name": "Book", "price": 12, "description": None}
        )

        # when
        response = await client.patch(
            f"{base}/bulk",
            json=[{"id": created.json()["id"], "label": "Notebook"}],
        )
        invalid = await client.patch(
            f"{base}/bulk", json=[{"id": created.json()["id"], "label": ""}]
        )

        # then
        assert response.status_code == 200
        assert response.json()[0]["name"] == "Notebook"
        assert response.json()[0]["price"] == 12
        assert invalid.status_code == 422
