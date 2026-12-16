"""Generate REST routes from enabled DataS operations and schema settings."""

import pytest

from fastsprout.actions import DataS, Service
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
)
from fastsprout.data import DataR, provide_datar
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest


class ItemEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    name: Field[str]
    secret: InternalField[str] = InternalField(default="hidden")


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


@pytest.mark.parametrize("base", [DataS, Service])
def test_rest_datas_rejects_non_entity_types(base: type[object]) -> None:
    with pytest.raises(FastSproutError, match="must be a FastSprout entity"):
        rest.datas(base)  # type: ignore[arg-type]


def test_rest_datas_rejects_unknown_options() -> None:
    with pytest.raises(FastSproutError, match="Unknown DataS options: patch"):
        rest.datas(ItemEntity, **{"patch": RenameSchema})  # type: ignore[call-arg]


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
