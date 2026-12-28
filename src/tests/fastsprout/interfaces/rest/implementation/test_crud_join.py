"""Join declared resources in CRUD responses."""

from typing import cast

import pytest

from fastsprout.actions import DataS, Join, Page
from fastsprout.actions.service.datas.types import DataSConfiguration
from fastsprout.boot import Boot
from fastsprout.core import (
    UUID,
    BaseSchema,
    DependencyInjector,
    FastSproutError,
    Field,
    InternalField,
    ReadField,
)
from fastsprout.data import DataR, Relationship, provide_datar
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.common.implementation.datas.read import (
    CrudRead,
    related_entity,
)
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestREST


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
)
class PublicationsService:
    config: DataSConfiguration[PublicationEntity, PublicationEntity] = (
        DataS.options(
            joins=(
                Join(
                    PublicationEntity.publisher_id,
                    PublisherEntity,
                    name="publisher",
                ),
            )
        )
    )


class ConfiguredPublicationsService(DataS[PublicationEntity]):
    config = DataS.options(
        page=PublicationPageSchema,
        joins=(
            Join(
                PublicationEntity.publisher_id,
                PublisherEntity,
                name="publisher",
            ),
        ),
    )


class InheritedPublicationsService(ConfiguredPublicationsService): ...


class ClearedPublicationsService(ConfiguredPublicationsService):
    config = DataS.options(joins=())


def test_datas_join_options_are_inherited_and_can_be_cleared() -> None:
    # given
    original = ConfiguredPublicationsService()

    # when
    inherited = InheritedPublicationsService()
    cleared = ClearedPublicationsService()

    # then
    assert len(original.joins) == len(inherited.joins) == 1
    assert cleared.joins == ()


@pytest.mark.parametrize(
    ("join", "message"),
    [
        (
            Join(PublicationEntity.publisher_id, PublisherEntity, name="title"),
            "Invalid DataS CRUD join 'title'",
        ),
        (
            Join(
                PublicationEntity.publisher_id, PublisherEntity, name="bad-name"
            ),
            "Invalid or duplicate DataS join name 'bad-name'",
        ),
        (
            Join(PublisherEntity.id, PublisherEntity, name="foreign"),
            "DataS join 'foreign' requires a readable field on PublicationEntity",
        ),
    ],
)
async def test_crud_join_rejects_invalid_declarations(
    join: Join[PublicationEntity, UUID] | Join[PublisherEntity, UUID],
    message: str,
) -> None:
    @rest.datas(
        PublicationEntity, joins=(cast(Join[PublicationEntity, UUID], join),)
    )
    class ConflictingService: ...

    class Catalog(Facade):
        publications: ConflictingService

    api = REST()
    api.include(Module(Catalog))
    app = api.asgi(Boot(api))
    with pytest.raises(FastSproutError, match=message):
        async with app.router.lifespan_context(app):
            pass


async def test_crud_join_requires_a_data_router() -> None:
    joins = (
        Join(PublicationEntity.publisher_id, PublisherEntity, name="publisher"),
    )
    reader = CrudRead(PublicationEntity, joins)
    with pytest.raises(FastSproutError, match="DataS CRUD join requires DataR"):
        await reader.serialize(
            PublicationEntity(title="Book", publisher_id=None),
            PublicationEntity,
            None,
        )


def test_crud_join_rejects_non_identifier_keys() -> None:
    # given
    join = Join(
        PublicationEntity.publisher_id, PublisherEntity, name="publisher"
    )
    row = PublicationEntity.model_construct(title="Book", publisher_id=[])

    # when
    with pytest.raises(FastSproutError) as failure:
        related_entity(join, {}, row)

    # then
    assert "Invalid key for DataS join" in str(failure.value)


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[DataR] = provide_datar


async def test_rest_datas_subclass_uses_configured_joins() -> None:
    # given
    @rest
    class BooksService(ConfiguredPublicationsService): ...

    class Catalog(Facade):
        books: BooksService

    api = REST()
    api.include(Module(Catalog, configure=configure))

    # when
    async with TestSQLite(PublisherEntity, PublicationEntity):
        async with DataR() as datar:
            publisher = await DataS(PublisherEntity).create(
                PublisherEntity(name="Press"), datar=datar
            )
        async with TestREST(api.asgi(Boot(api))) as client:
            response = await client.post(
                "/api/catalog/v0/books",
                json={"title": "Book", "publisher_id": str(publisher.id)},
            )

            # then
            assert response.status_code == 201
            assert response.json()["publisher"] == {
                "id": str(publisher.id),
                "name": "Press",
            }
            assert "publisher_id" not in response.json()
            listing = await client.get("/api/catalog/v0/books")
            assert listing.json()["source"] == "catalog"
            assert listing.json()["items"] == [response.json()]


@pytest.mark.asyncio
async def test_crud_join_projects_related_fields_and_keeps_unmatched_rows() -> (
    None
):
    api = REST()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestSQLite(PublisherEntity, PublicationEntity):
        async with DataR() as datar:
            publisher = await DataS(PublisherEntity).create(
                PublisherEntity(name="Press"), datar=datar
            )
        async with TestREST(api.asgi(Boot(api))) as client:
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
