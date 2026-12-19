"""Generate REST routes from enabled DataS operations and schema settings."""

from typing import Self

import pytest
from pydantic import model_validator

from fastsprout.actions import DataS, Page, Service
from fastsprout.boot import Boot
from fastsprout.core import (
    UUID,
    BaseSchema,
    DependencyInjector,
    Depends,
    FastSproutError,
    Field,
    InternalField,
    ReadField,
    Schema,
    WriteDTO,
    dataclass,
)
from fastsprout.data import DataR, provide_datar
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.data.entity import Entitieable
from fastsprout.interfaces.common.declaration import (
    GroupActionBinding,
    bindings,
)
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest


class ItemEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    name: Field[str]
    secret: InternalField[str] = InternalField(default="hidden")

    @model_validator(mode="after")
    def reject_reserved_name(self) -> Self:
        if self.name == "Reserved":
            raise ValueError("This name is reserved")
        return self


class RenameSchema(BaseSchema):
    name: str


@rest.datas(
    ItemEntity,
    patch_schema=RenameSchema,
    operations=frozenset({"create", "get", "list", "patch", "delete"}),
)
class ItemsService: ...


@rest.datas(ItemEntity, operations=frozenset({"create", "get"}))
class ArchivedService:
    @rest.post("/archive", status_code="HTTP_201_CREATED")
    async def create(
        self, entity: ItemEntity, datar: DataR = Depends()
    ) -> ItemEntity:
        return await DataS(ItemEntity).create(entity, datar=datar)


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def test_rest_exposes_datas_subclasses() -> None:
    # given
    @rest
    class ProductsService(DataS[ItemEntity]):
        config = DataS.options(operations=frozenset({"create", "get"}))

    @rest(tags=["featured"])
    class FeaturedService(DataS[ItemEntity]): ...

    class Catalog(Facade):
        products: ProductsService
        featured: FeaturedService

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


@pytest.mark.parametrize("base", [DataS, Service])
def test_rest_datas_rejects_non_entity_types(base: type[object]) -> None:
    with pytest.raises(FastSproutError, match="must be a FastSprout entity"):
        rest.datas(base)  # type: ignore[arg-type]


def test_rest_datas_rejects_the_base_service() -> None:
    with pytest.raises(FastSproutError, match="must decorate a service class"):
        rest.datas(ItemEntity)(DataS)


def test_rest_datas_rejects_unknown_options() -> None:
    with pytest.raises(FastSproutError, match="Unknown DataS options: patch"):
        rest.datas(ItemEntity, **{"patch": RenameSchema})  # type: ignore[call-arg]


def test_rest_datas_rejects_a_binding_on_an_unrelated_group() -> None:
    # given
    binding = next(
        entry
        for entry in bindings(ItemsService)
        if isinstance(entry, GroupActionBinding)
    )

    # when
    actions = binding.bind(object(), ())

    # then
    with pytest.raises(FastSproutError, match="requires a DataS service"):
        list(actions)


async def test_rest_datas_rejects_an_unresolved_page_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    monkeypatch.setattr(Page, "__class_getitem__", lambda item: object())

    # when
    app = api.asgi(Boot(api))

    # then
    with pytest.raises(
        FastSproutError, match="could not build the page schema"
    ):
        async with TestRest(app):
            pass


@pytest.mark.asyncio
async def test_crud_publishes_only_public_fields_and_enabled_operations() -> (
    None
):
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(ItemEntity), TestRest(api.asgi(Boot(api))) as client:
        base = "/api/test-crud/v0"
        docs = (await client.get(f"{base}/openapi.json")).json()
        assert set(docs["paths"]["/items"]) == {"get", "post"}
        assert set(docs["paths"]["/archive"]) == {"post"}
        assert set(docs["paths"]["/archived/{id}"]) == {"get"}
        assert "/archived" not in docs["paths"]
        assert set(docs["paths"]["/items/{id}"]) == {"get", "patch", "delete"}
        key = docs["paths"]["/items/{id}"]["get"]["parameters"][0]
        assert key["schema"]["format"] == "uuid"
        assert "404" in docs["paths"]["/items/{id}"]["get"]["responses"]

        invalid = await client.post(
            f"{base}/items", json={"name": "Book", "secret": "wrong"}
        )
        assert invalid.status_code == 422
        reserved = await client.post(f"{base}/items", json={"name": "Reserved"})
        assert reserved.status_code == 422
        assert reserved.json()["detail"][0]["loc"] == ["body"]
        created = await client.post(f"{base}/items", json={"name": "Book"})
        assert created.status_code == 201
        item = created.json()
        assert set(item) == {"id", "name"}

        path = f"{base}/items/{item['id']}"
        patched = await client.patch(path, json={"name": "Notebook"})
        assert patched.json() == {**item, "name": "Notebook"}
        listing = (await client.get(f"{base}/items")).json()
        assert listing["items"] == [patched.json()]
        assert (
            await client.put(path, json={"name": "ignored"})
        ).status_code == 405
        deleted = await client.delete(path)
        assert deleted.status_code == 204 and not deleted.content
        assert (await client.get(path)).status_code == 404
        assert (
            await client.patch(path, json={"name": "Missing"})
        ).status_code == 404


class ItemCreateDTO(WriteDTO, ItemEntity): ...


@dataclass
class PlainInputSchema(Schema):
    name: str


@dataclass
class UnvalidatedEntity(Entitieable[int, None]):
    id: ReadField[int]


@pytest.mark.parametrize(
    ("entity", "schema", "message"),
    [
        (
            ItemEntity,
            PlainInputSchema,
            "create requires a validated body schema",
        ),
        (
            UnvalidatedEntity,
            PlainInputSchema,
            "requires a validated DataS entity",
        ),
    ],
)
async def test_rest_datas_rejects_unvalidated_models(
    entity: type[Entitieable], schema: type[Schema], message: str
) -> None:
    @rest.datas(entity, create_schema=schema, operations=frozenset({"create"}))
    class InvalidService: ...

    class Inventory(Facade):
        invalid: InvalidService

    api = Rest()
    api.include(Module(Inventory))
    app = api.asgi(Boot(api))
    with pytest.raises(FastSproutError, match=message):
        async with app.router.lifespan_context(app):
            pass


async def test_rest_datas_projects_writable_fields_from_dto() -> None:
    @rest.datas(
        ItemEntity,
        create_schema=ItemCreateDTO,
        operations=frozenset({"create"}),
    )
    class DTOItemsService: ...

    class Inventory(Facade):
        items: DTOItemsService

    api = Rest()
    api.include(Module(Inventory, configure=configure))
    async with TestSQLite(ItemEntity), TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/inventory/v0/dto-items", json={"name": "Book"}
        )
        assert response.status_code == 201
        assert response.json()["name"] == "Book"
        assert "secret" not in response.json()
