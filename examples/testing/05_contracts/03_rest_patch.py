"""The same REST contract also tests a configured PATCH schema."""

from fastsprout.actions import DataS
from fastsprout.core import UUID, BaseSchema, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.interfaces.rest import rest
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import BaseTestRESTDataS


class RatingEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    score: Field[int] = Field(ge=0, le=5)


class RatingSchema(BaseSchema):
    score: Field[int] = Field(ge=0, le=5)


@rest
class RatingsService(DataS[RatingEntity]):
    config = DataS.options(
        create_schema=RatingSchema, patch_schema=RatingSchema
    )


class TestRatings(BaseTestRESTDataS[RatingEntity]):
    service = RatingsService
    backend = TestSQLite
