"""Expose DataS services through REST declarations."""

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.common.declaration import (
    GroupActionBinding,
    bindings,
)
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest

from .test_crud import ItemEntity, UnvalidatedEntity, configure


class CountSchema(BaseSchema):
    count: int


async def test_rest_exposes_datas_subclasses() -> None:
    # given
    @rest
    class ProductsService(DataS[ItemEntity]):
        config = DataS.options(operations=frozenset({"create", "get"}))

    @rest(tags=["featured"])
    class FeaturedService(DataS[ItemEntity]):
        @rest.query
        async def stats(self) -> CountSchema:
            return CountSchema(count=await self.count())

    @rest
    class EmptyService(DataS[UnvalidatedEntity]):
        config = DataS.options(operations=frozenset())

        @rest.query
        async def stats(self) -> CountSchema:
            return CountSchema(count=0)

    class Catalog(Facade):
        products: ProductsService
        featured: FeaturedService
        empty: EmptyService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with TestSQLite(ItemEntity), TestRest(api.asgi(Boot(api))) as client:
        base = "/api/catalog/v0"
        created = await client.post(f"{base}/products", json={"name": "Book"})
        schema = (await client.get(f"{base}/openapi.json")).json()

        # then
        assert created.status_code == 201
        assert (
            await client.get(f"{base}/products/{created.json()['id']}")
        ).json()["name"] == "Book"
        assert set(schema["paths"]["/products"]) == {"post"}
        assert set(schema["paths"]["/products/{id}"]) == {"get"}
        assert set(schema["paths"]["/featured"]) == {"get", "post"}
        assert schema["paths"]["/featured"]["get"]["tags"] == ["featured"]
        assert (await client.get(f"{base}/featured/stats")).json() == {
            "count": 1
        }
        assert (await client.get(f"{base}/empty")).json() == {"count": 0}


def test_rest_does_not_repeat_inherited_datas_binding() -> None:
    # given
    @rest
    class ParentService(DataS[ItemEntity]): ...

    # when
    @rest
    class ChildService(ParentService): ...

    # then
    assert (
        sum(
            isinstance(binding, GroupActionBinding)
            for binding in bindings(ChildService)
        )
        == 1
    )
