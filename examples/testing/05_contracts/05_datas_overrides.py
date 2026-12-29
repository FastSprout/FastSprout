"""Supply domain-specific samples to the shared DataS checks."""

from fastsprout.actions import DataS
from fastsprout.core import UUID, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.data import TestSQLite


class ProductEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    name: Field[str]


class ProductsService(DataS[ProductEntity]): ...


class TestProducts(BaseTestDataS[ProductEntity]):
    service = ProductsService
    backend = TestSQLite
    sample = ProductEntity(name="Notebook")
    updated_sample = ProductEntity(id=sample.id, name="Notebook, large")
