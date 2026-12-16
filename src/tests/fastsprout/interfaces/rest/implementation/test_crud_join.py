"""Join declared resources in CRUD responses."""

import pytest

from fastsprout.actions import DataS, Join, Page
from fastsprout.boot import Boot
from fastsprout.core import (
    UUID,
    BaseSchema,
    DependencyInjector,
    Field,
    InternalField,
    ReadField,
)
from fastsprout.data import DataR, Relationship, provide_datar
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest


class PublisherEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    name: Field[str]
    secret: InternalField[str] = InternalField(default="hidden")


class PublicationEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str]
    publisher: Field[PublisherEntity | None] = Relationship()
    publisher_id: Field[UUID | None]


class PublicationPatchSchema(BaseSchema):
    publisher_id: UUID | None


class PublicationPageSchema(Page[PublicationEntity]):
    source: str = "catalog"


@rest.datas(
    PublicationEntity,
    patch_schema=PublicationPatchSchema,
    page=PublicationPageSchema,
    joins=(
        Join(PublicationEntity.publisher_id, PublisherEntity, name="publisher"),
    ),
)
class PublicationsService: ...


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


@pytest.mark.asyncio
async def test_crud_join_projects_related_fields_and_keeps_unmatched_rows() -> (
    None
):
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(PublisherEntity, PublicationEntity):
        async with DataR() as datar:
            publisher = await DataS(PublisherEntity).create(
                PublisherEntity(name="Press"), datar=datar
            )
        async with TestRest(api.asgi(Boot(api))) as client:
            base = "/api/test-crud-join/v0"
            path = f"{base}/publications"
            created = await client.post(
                path,
                json={"title": "Linked", "publisher_id": str(publisher.id)},
            )
            assert created.status_code == 201
            joined = {"id": str(publisher.id), "name": "Press"}
            assert created.json()["publisher"] == joined
            assert "publisher_id" not in created.json()
            unlinked = await client.post(path, json={"title": "Unlinked"})
            assert unlinked.status_code == 201
            assert unlinked.json()["publisher"] is None

            listing = await client.get(path)
            assert listing.status_code == 200
            assert listing.json()["source"] == "catalog"
            rows = listing.json()["items"]
            assert all("publisher_id" not in row for row in rows)
            related = {item["title"]: item["publisher"] for item in rows}
            assert related == {
                "Linked": joined,
                "Unlinked": None,
            }
            item_path = f"{path}/{created.json()['id']}"
            item = await client.get(item_path)
            assert item.json()["publisher"] == joined
            assert "publisher_id" not in item.json()

            replaced = await client.put(
                item_path, json={"title": "Replaced", "publisher_id": None}
            )
            assert replaced.status_code == 200
            assert replaced.json()["publisher"] is None
            assert "publisher_id" not in replaced.json()
            patched = await client.patch(
                item_path, json={"publisher_id": str(publisher.id)}
            )
            assert patched.status_code == 200
            assert patched.json()["title"] == "Replaced"
            assert patched.json()["publisher"] == joined
            assert "publisher_id" not in patched.json()
            assert (await client.get(item_path)).json() == patched.json()

            docs = (await client.get(f"{base}/openapi.json")).json()
            models = docs["components"]["schemas"]
            properties = models["PublicationEntityReadWithJoins"]["properties"]
            assert set(properties) == {"id", "title", "publisher"}
            assert set(models["PublisherEntityRead"]["properties"]) == {
                "id",
                "name",
            }
            for path, method, status in (
                ("/publications", "post", "201"),
                ("/publications/{id}", "put", "200"),
                ("/publications/{id}", "patch", "200"),
            ):
                response = docs["paths"][path][method]["responses"][status]
                assert response["content"]["application/json"]["schema"] == {
                    "$ref": "#/components/schemas/PublicationEntityReadWithJoins"
                }

            deleted = await client.delete(item_path)
            assert deleted.status_code == 204
            assert deleted.content == b""
