"""Exercise the DataS contract with a user service and backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import patch

from fastsprout.actions import DataS
from fastsprout.core.types import AnyIterable
from fastsprout.data import DataR
from fastsprout.data.streams.protocols import AsyncEntityStreamable
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.core import then
from fastsprout.testing.data import TestSQLite
from tests.fastsprout.actions.service.datas.common import (
    MemoryAbility,
    MemoryQuery,
    MemoryRecordEntity,
)
from tests.fastsprout.testing.actions.entities import BookEntity
from tests.type_checking import TypeChecker


class BooksService(DataS[BookEntity]): ...


class ContractMemoryAbility(MemoryAbility):
    async def upsert(self, entity: MemoryRecordEntity) -> MemoryRecordEntity:
        return await self.update(entity)

    async def bulk_upsert(
        self, entities: AnyIterable[MemoryRecordEntity]
    ) -> list[MemoryRecordEntity]:
        return await self.bulk_update(entities)


@asynccontextmanager
async def memory_backend(
    entity: type[MemoryRecordEntity],
) -> AsyncIterator[None]:
    memory = ContractMemoryAbility()

    def ability(datar: DataR, model: type[MemoryRecordEntity]) -> MemoryAbility:
        assert model is entity
        memory.contexts.append(datar)
        return memory

    def stream(
        datar: DataR, query: MemoryQuery
    ) -> AsyncEntityStreamable[MemoryRecordEntity]:
        return ability(datar, query.entity).stream(query)

    with (
        patch.object(DataR, "ability", ability),
        patch.object(DataR, "stream", stream),
    ):
        yield


class RecordsService(DataS[MemoryRecordEntity]): ...


class TestMemoryRecords(BaseTestDataS[MemoryRecordEntity]):
    service = RecordsService
    backend = memory_backend


class TestBooks(BaseTestDataS[BookEntity]):
    service = BooksService
    backend = TestSQLite

    @then("the project service is used")
    async def test_uses_the_project_service(
        self, data_service: DataS[BookEntity]
    ) -> None:
        assert isinstance(data_service, BooksService)

    async def test_update_uses_the_original_id(
        self, entity: BookEntity, updated_entity: BookEntity
    ) -> None:
        assert entity.id == updated_entity.id


class TestCustomBooks(BaseTestDataS[BookEntity]):
    service = BooksService
    backend = TestSQLite
    sample = BookEntity(title="Dune")
    updated_sample = BookEntity(id=sample.id, title="Dune Messiah")

    async def test_samples_are_copied(self, entity: BookEntity) -> None:
        assert entity is not self.sample
        assert entity.title == "Dune"


class TestPartiallyCustomBooks(BaseTestDataS[BookEntity]):
    service = BooksService
    backend = TestSQLite
    sample = BookEntity(title="Provided")

    async def test_generated_update_matches_sample(
        self, entity: BookEntity, updated_entity: BookEntity
    ) -> None:
        assert entity.id == updated_entity.id
        assert entity != updated_entity


def test_datas_contract_typing(type_checker: TypeChecker) -> None:
    type_checker.check(Path(__file__).with_name("datas_typing.py.txt"))
