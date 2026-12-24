"""Run the shared DataS checks with an isolated database and valid entity."""

from fastsprout.actions import DataS
from fastsprout.core import UUID, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.data import TestSQLite


class TitleEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str]


class BooksService(DataS[TitleEntity]): ...


class TestBooks(BaseTestDataS[TitleEntity]):
    service = BooksService
    backend = TestSQLite
