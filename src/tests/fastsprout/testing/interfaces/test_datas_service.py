"""Exercise the shared REST contract against an actual application."""

from httpx import AsyncClient

from fastsprout.actions import DataS
from fastsprout.core import (
    UUID,
    BaseSchema,
    FastSproutError,
    Field,
    ReadField,
    WriteDTO,
)
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.data.capabilities.query import FieldPredicate
from fastsprout.interfaces.rest import FastAPI, rest
from fastsprout.testing.core import pytest
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import BaseTestRESTDataS
from fastsprout.testing.interfaces.datas_helpers import find_resource
from tests.fastsprout.testing.actions.entities import BookEntity

from .schemas import BookCreateSchema


class ConstrainedBookEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str] = Field(min_length=1, max_length=4)
    quantity: Field[int] = Field(ge=0, le=5)
    owner: Field[UUID]


class BookRequestSchema(BaseSchema):
    title: Field[str] = Field(alias="book-title", min_length=1, max_length=4)
    quantity: Field[int] = Field(ge=0, le=5)
    owner: Field[UUID]


class RangeSchema(BaseSchema):
    minimum_quantity: Field[int | None] = Field(default=None, ge=0, le=5)


@rest
class RangeBooksService(DataS[ConstrainedBookEntity]):
    filter_schema = RangeSchema

    def apply_filters(
        self, filters: BaseSchema
    ) -> tuple[FieldPredicate[ConstrainedBookEntity], ...]:
        assert isinstance(filters, RangeSchema)
        if filters.minimum_quantity is None:
            return ()
        return (ConstrainedBookEntity.quantity.gte(filters.minimum_quantity),)


class BookCreateDTO(WriteDTO, ConstrainedBookEntity): ...


@rest
class BooksService(DataS[BookEntity]): ...


@rest
class BooksWithPatchService(DataS[BookEntity]):
    config = DataS.options(patch_schema=BookCreateSchema)


class BookFilterSchema(BaseSchema):
    title: Field[str | None] = Field(
        default=None, min_length=2, alias="book-title"
    )
    quantity: Field[int | None] = Field(default=None, ge=0, le=5)
    owner: UUID | None = None


@rest
class ConstrainedBooksService(DataS[ConstrainedBookEntity]):
    filter_schema = BookFilterSchema


@rest
class SchemaBooksService(DataS[ConstrainedBookEntity]):
    config = DataS.options(create_schema=BookRequestSchema)


@rest
class DTOBooksService(DataS[ConstrainedBookEntity]):
    config = DataS.options(create_schema=BookCreateDTO)


@rest.datas(operations={"list"})
class LimitedBooksService(DataS[BookEntity]):
    config = DataS.options(operations=frozenset({"get", "list"}))


class TestBooksREST(BaseTestRESTDataS[BookEntity]):
    service = BooksService
    backend = TestSQLite


class TestBooksRESTWithPatch(BaseTestRESTDataS[BookEntity]):
    service = BooksWithPatchService
    backend = TestSQLite


class TestConstrainedBooksREST(BaseTestRESTDataS[ConstrainedBookEntity]):
    service = ConstrainedBooksService
    backend = TestSQLite


class TestSchemaBooksREST(BaseTestRESTDataS[ConstrainedBookEntity]):
    service = SchemaBooksService
    backend = TestSQLite


class TestDTOBooksREST(BaseTestRESTDataS[ConstrainedBookEntity]):
    service = DTOBooksService
    backend = TestSQLite


class TestLimitedBooksREST(BaseTestRESTDataS[BookEntity]):
    service = LimitedBooksService
    backend = TestSQLite


def test_missing_service_route_reports_a_framework_error() -> None:
    with pytest.raises(FastSproutError, match="Cannot identify REST path"):
        find_resource(FastAPI(), BooksService)


class TestRangeREST(BaseTestRESTDataS[ConstrainedBookEntity]):
    service = RangeBooksService
    backend = TestSQLite

    async def test_range(
        self,
        rest_api: tuple[AsyncClient, str],
        reference_service: DataS[ConstrainedBookEntity],
        bulk_entities: list[ConstrainedBookEntity],
    ) -> None:
        client, path = rest_api
        for quantity, book in enumerate(bulk_entities):
            book.quantity = quantity
            await reference_service.create(book)
        result = await client.get(path, params={"minimum-quantity": 1})
        assert result.status_code == 200
        assert [item["quantity"] for item in result.json()["items"]] == [1]
        invalid = await client.get(path, params={"minimum-quantity": -1})
        assert invalid.status_code == 422

    async def test_wrong_filter_type(
        self, data_service: DataS[ConstrainedBookEntity]
    ) -> None:
        with pytest.raises(FastSproutError, match="filter schema"):
            await data_service.list(filters=BookFilterSchema())
        assert (await data_service.list()).total == 0
