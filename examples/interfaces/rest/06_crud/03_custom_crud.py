"""Patch a product through generated CRUD and a custom REST action."""

import asyncio

from fastsprout.actions import DataS
from fastsprout.actions.service.datas import DataSOperation
from fastsprout.boot import Boot
from fastsprout.core import (
    UUID,
    BaseSchema,
    DependencyInjector,
    Depends,
    Field,
    PositiveInt,
    ReadField,
)
from fastsprout.data import DataR, provide_datar
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest


class ProductEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    name: Field[str]
    price: Field[PositiveInt]


class ProductPriceSchema(BaseSchema):
    price: PositiveInt


class ProductPriceChangeSchema(ProductPriceSchema):
    product_id: UUID


def audit_price_change(operation: DataSOperation) -> None:
    if operation == "patch":
        print("Audit: patch")


@rest.datas(
    ProductEntity,
    patch_schema=ProductPriceSchema,
    dependencies=(Depends(audit_price_change),),
)
class ProductsService:
    @rest.patch("/admin/products/price")
    async def change_price(
        self, request: ProductPriceChangeSchema
    ) -> ProductEntity:
        assert isinstance(self, DataS)
        return await self.patch(
            request.product_id, ProductPriceSchema(price=request.price)
        )


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    app = api.asgi(Boot(api))
    prefix = "/api/03-custom-crud/v0"
    async with TestSQLite(ProductEntity):
        async with DataR() as datar:
            product = await DataS(ProductEntity).create(
                ProductEntity(name="Notebook", price=12), datar=datar
            )
        async with TestRest(app) as client:
            path = f"{prefix}/products/{product.id}"
            patch = await client.patch(path, json={"price": 15})
            patch.raise_for_status()
            print(patch.json()["name"], patch.json()["price"])

            custom = await client.patch(
                f"{prefix}/admin/products/price",
                json={"product_id": str(product.id), "price": 18},
            )
            custom.raise_for_status()
            stored = await client.get(path)
            stored.raise_for_status()
            assert stored.json() == custom.json()
            print(stored.json()["name"], stored.json()["price"])


if __name__ == "__main__":
    asyncio.run(main())
