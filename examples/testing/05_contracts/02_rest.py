"""Run the DataS and REST contract tests without defining routes or fixtures."""

from fastsprout.actions import DataS
from fastsprout.core import UUID, BaseSchema, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.rest import rest
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import BaseTestRestDataS


class ExampleBookEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str] = Field(min_length=1, max_length=40)
    quantity: Field[int] = Field(ge=0)
    owner: Field[UUID]


class BookFilterSchema(BaseSchema):
    quantity: Field[int | None] = Field(default=None, ge=0)
    owner: UUID | None = None


@rest
class BooksService(DataS[ExampleBookEntity]):
    filter_schema = BookFilterSchema


class TestBooksRest(BaseTestRestDataS[ExampleBookEntity]):
    service = BooksService
    backend = TestSQLite
