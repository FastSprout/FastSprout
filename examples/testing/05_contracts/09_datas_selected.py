"""Test a data service with only selected operations enabled."""

from fastsprout.actions import DataS
from fastsprout.core import UUID, Decimal, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.data import TestSQLite


class ArticleEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str] = Field(min_length=2, max_length=20)
    score: Field[int] = Field(default=5, ge=1, le=10)
    price: Field[Decimal] = Field(default=Decimal("2"), gt=1, lt=3)


class ArticlesService(DataS[ArticleEntity]):
    config = DataS.options(operations=frozenset({"get", "update", "find_all"}))


class TestArticles(BaseTestDataS[ArticleEntity]):
    service = ArticlesService
    backend = TestSQLite
    sample = ArticleEntity(title="Draft")
    updated_sample = ArticleEntity(id=sample.id, title="Published", score=9)
