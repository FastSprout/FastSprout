"""Entity used to exercise the reusable DataS contract."""

from fastsprout.core import UUID, Field, ReadField, WriteField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey


class BookEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str]


class ConstrainedEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    name: Field[str] = Field(min_length=3, max_length=10)
    quantity: Field[int] = Field(default=2, ge=1, le=3)
    secret: WriteField[int] = WriteField(default=2, ge=1, le=3)
