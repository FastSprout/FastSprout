"""Expose a configured DataS create schema through REST."""

from pydantic import Field as PydanticField

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, ReadDTO
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest

from .test_crud import configure
from .test_datas_declaration import ProductEntity, RenameProductSchema


class ProductCreateSchema(BaseSchema):
    name: str = PydanticField(min_length=1)
    price: int = PydanticField(gt=0)
    description: str | None = None


async def test_create_schema_applies_to_single_and_bulk_routes() -> None:
    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(
            create_schema=ProductCreateSchema, patch_schema=RenameProductSchema
        )

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        created = await client.post(base, json={"name": "Book", "price": 12})
        invalid = await client.post(base, json={"name": "", "price": 12})
        bulk = await client.post(
            f"{base}/bulk", json=[{"name": "Pen", "price": 3}]
        )
        invalid_bulk = await client.post(
            f"{base}/bulk", json=[{"name": "Pen", "price": 0}]
        )
        patched = await client.patch(
            f"{base}/{created.json()['id']}", json={"label": "Notebook"}
        )
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    assert created.status_code == 201
    assert invalid.status_code == 422
    assert bulk.status_code == 201
    assert bulk.json()[0]["name"] == "Pen"
    assert invalid_bulk.status_code == 422
    assert patched.status_code == 200
    assert patched.json()["name"] == "Notebook"
    assert "ProductCreateSchema" in schema["components"]["schemas"]


class ProductUpdateSchema(BaseSchema):
    name: str = PydanticField(min_length=1)
    price: int = PydanticField(gt=0)
    description: str | None = None


class ProductRead(ReadDTO, ProductEntity): ...


async def test_read_schema_applies_to_crud_routes() -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity, ProductRead]):
        config = DataS.options(read_schema=ProductRead)

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        created = await client.post(
            base, json={"name": "Book", "price": 12, "description": None}
        )
        found = await client.get(f"{base}/{created.json()['id']}")
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert created.status_code == 201
    assert found.status_code == 200
    assert found.json()["name"] == "Book"
    response = schema["paths"]["/products/{id}"]["get"]["responses"]["200"]
    assert response["content"]["application/json"]["schema"]["$ref"].endswith(
        "/ProductEntityRead"
    )


async def test_update_schema_applies_to_single_and_bulk_routes() -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(update_schema=ProductUpdateSchema)

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        created = await client.post(
            base, json={"name": "Book", "price": 12, "description": None}
        )
        key = created.json()["id"]
        updated = await client.put(f"{base}/{key}", json={"price": 15})
        invalid = await client.put(f"{base}/{key}", json={"price": 0})
        bulk = await client.put(f"{base}/bulk", json=[{"id": key, "price": 20}])
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert updated.status_code == 200
    assert updated.json()["price"] == 15
    assert updated.json()["name"] == "Book"
    assert invalid.status_code == 422
    assert bulk.status_code == 200
    assert bulk.json()[0]["price"] == 20
    assert any(
        "ProductUpdateSchema" in name
        for name in schema["components"]["schemas"]
    )
