"""Expose DataS services through REST declarations."""

import pytest
from pydantic import AliasChoices, AliasPath
from pydantic import Field as PydanticField

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import UUID, BaseSchema, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.common.declaration import (
    GroupActionBinding,
    bindings,
    prepare_action,
)
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestREST

from .test_crud import ItemEntity, UnvalidatedEntity, configure


class CountSchema(BaseSchema):
    count: int


class ProductEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    name: Field[str]
    price: Field[int]
    description: Field[str | None]


class RenameProductSchema(BaseSchema):
    name: str = PydanticField(alias="label", min_length=1)


class RenameProductValidationSchema(BaseSchema):
    name: str = PydanticField(validation_alias="label", min_length=1)


class RenameProductChoicesSchema(BaseSchema):
    name: str = PydanticField(
        validation_alias=AliasChoices("label", "product-name"), min_length=1
    )


class RenameProductPathSchema(BaseSchema):
    name: str = PydanticField(
        validation_alias=AliasPath("data", "label"), min_length=1
    )


async def test_rest_uses_patch_schema_from_datas_options() -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(patch_schema=RenameProductSchema)

    class Catalog(Facade):
        products: ProductsService

    api = REST()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestREST(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        created = await client.post(
            base, json={"name": "Notebook", "price": 12, "description": None}
        )
        path = f"{base}/{created.json()['id']}"
        updated = await client.patch(path, json={"label": "Book"})
        invalid = await client.patch(path, json={"label": ""})
        bulk = await client.patch(
            f"{base}/bulk", json=[{"id": created.json()["id"], "label": "Pen"}]
        )

    # then
    assert updated.status_code == 200
    assert updated.json() == {**created.json(), "name": "Book"}
    assert invalid.status_code == 422
    assert bulk.status_code == 200
    assert bulk.json() == [{**created.json(), "name": "Pen"}]


async def test_rest_put_updates_only_supplied_fields() -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]): ...

    class Catalog(Facade):
        products: ProductsService

    api = REST()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestREST(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        created = await client.post(
            base, json={"name": "Notebook", "price": 12, "description": "A5"}
        )
        path = f"{base}/{created.json()['id']}"
        updated = await client.put(path, json={"name": "Book", "price": 15})
        cleared = await client.put(path, json={"description": None})
        invalid = await client.put(path, json={"price": None})
        unknown = await client.put(path, json={"unknown": 1})
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

        # then
        assert updated.status_code == 200
        assert updated.json() == {
            **created.json(),
            "name": "Book",
            "price": 15,
        }
        assert cleared.json() == {**updated.json(), "description": None}
        assert invalid.status_code == 422
        assert unknown.status_code == 422
        body = schema["paths"]["/products/{id}"]["put"]["requestBody"]
        reference = body["content"]["application/json"]["schema"]["$ref"]
        update = schema["components"]["schemas"][reference.rsplit("/", 1)[-1]]
        assert "price" not in update.get("required", [])
        assert update["properties"]["price"]["type"] == "integer"
        assert "default" not in update["properties"]["price"]


@pytest.mark.parametrize(
    ("update_schema", "valid", "invalid"),
    [
        (RenameProductSchema, {"label": "Book"}, {"label": ""}),
        (RenameProductValidationSchema, {"label": "Book"}, {"label": ""}),
        (RenameProductChoicesSchema, {"product-name": "Book"}, {"label": ""}),
        (
            RenameProductPathSchema,
            {"data": {"label": "Book"}},
            {"data": {"label": ""}},
        ),
    ],
)
async def test_rest_put_preserves_configured_schema_alias_and_constraints(
    update_schema: type[BaseSchema],
    valid: dict[str, str | dict[str, str]],
    invalid: dict[str, str | dict[str, str]],
) -> None:
    # given
    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(update_schema=update_schema)

    class Catalog(Facade):
        products: ProductsService

    api = REST()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestREST(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        created = await client.post(
            base, json={"name": "Notebook", "price": 12, "description": "A5"}
        )
        path = f"{base}/{created.json()['id']}"
        updated = await client.put(path, json=valid)
        rejected = await client.put(path, json=invalid)

        # then
        assert updated.status_code == 200
        assert updated.json() == {**created.json(), "name": "Book"}
        assert rejected.status_code == 422


async def test_custom_put_replaces_the_generated_update_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class ProductsService(DataS[ProductEntity]): ...

    async def update(
        self: ProductsService, id: UUID, data: RenameProductSchema
    ) -> RenameProductSchema:
        return data

    action = prepare_action(update, rest.put("/override/{id}"))
    monkeypatch.setattr(ProductsService, "update", action)
    rest(ProductsService)

    class Catalog(Facade):
        products: ProductsService

    api = REST()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestREST(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0"
        created = await client.post(
            f"{base}/products",
            json={"name": "Notebook", "price": 12, "description": "A5"},
        )
        identifier = created.json()["id"]
        custom = await client.put(
            f"{base}/override/{identifier}", json={"label": "Book"}
        )
        generated = await client.put(
            f"{base}/products/{identifier}", json={"name": "Book"}
        )

        # then
        assert custom.status_code == 200
        assert custom.json() == {"label": "Book"}
        assert generated.status_code == 405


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

    api = REST()
    api.include(Module(Catalog, configure=configure))

    # when
    async with TestSQLite(ItemEntity), TestREST(api.asgi(Boot(api))) as client:
        base = "/api/catalog/v0"
        created = await client.post(f"{base}/products", json={"name": "Book"})
        invalid = await client.put(
            f"{base}/featured/{created.json()['id']}",
            json={"name": "Reserved"},
        )
        schema = (await client.get(f"{base}/openapi.json")).json()

        # then
        assert created.status_code == 201
        assert invalid.status_code == 422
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
