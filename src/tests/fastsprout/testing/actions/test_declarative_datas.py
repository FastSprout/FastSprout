"""Exercise the DataS contract with a user service and backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastsprout.actions import DataS
from fastsprout.core import UUID, ReadField
from fastsprout.core.types import AnyIterable
from fastsprout.data import DataR
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.data.streams.protocols import AsyncEntityStreamable
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.actions.samples import bound_cases, equality_cases
from fastsprout.testing.core import pytest, then
from fastsprout.testing.data import TestSQLite
from tests.fastsprout.actions.service.datas.common import (
    MemoryAbility,
    MemoryQuery,
    MemoryRecordEntity,
)
from tests.fastsprout.testing.actions.entities import (
    BookEntity,
    ConstrainedEntity,
)
from tests.type_checking import TypeChecker


class BooksService(DataS[BookEntity]): ...


class LimitedBooksService(DataS[BookEntity]):
    config = DataS.options(operations=frozenset({"get", "update", "find_all"}))


class ConstrainedService(DataS[ConstrainedEntity]):
    config = DataS.options(operations=frozenset({"find_all"}))


class FixedEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")


class FixedService(DataS[FixedEntity]):
    config = DataS.options(operations=frozenset({"get"}))


class ContractMemoryAbility(MemoryAbility):
    async def find_all(self, query: MemoryQuery) -> list[MemoryRecordEntity]:
        return await self.stream(query).to_list()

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

    @pytest.mark.parametrize("broken_filter", [0, 1, 2])
    async def test_query_contract_rejects_missing_results(
        self,
        data_service: DataS[BookEntity],
        reference_service: DataS[BookEntity],
        bulk_entities: list[BookEntity],
        broken_filter: int,
    ) -> None:
        responses = [[bulk_entities[0]]] * broken_filter + [bulk_entities]
        with (
            patch.object(
                data_service,
                "find_all",
                new_callable=AsyncMock,
                side_effect=responses,
            ),
            pytest.raises(AssertionError),
        ):
            await self.test_find_all_selected_entity(
                data_service, reference_service, bulk_entities
            )


class TestConstrained(BaseTestDataS[ConstrainedEntity]):
    service = ConstrainedService
    backend = TestSQLite

    @pytest.mark.parametrize("broken_index", range(6))
    async def test_query_contract_rejects_broken_boundaries(
        self,
        data_service: DataS[ConstrainedEntity],
        reference_service: DataS[ConstrainedEntity],
        bulk_entities: list[ConstrainedEntity],
        broken_index: int,
    ) -> None:
        responses = (
            [[bulk_entities[0]]] * 3
            + [matching for _, matching in bound_cases(bulk_entities)]
            + [matching for _, matching in equality_cases(bulk_entities)]
        )
        position = 3 + broken_index
        responses[position] = [] if responses[position] else bulk_entities
        with (
            patch.object(
                data_service,
                "find_all",
                new_callable=AsyncMock,
                side_effect=responses,
            ),
            pytest.raises(AssertionError),
        ):
            await self.test_find_all_selected_entity(
                data_service, reference_service, bulk_entities
            )


class TestLimitedBooks(BaseTestDataS[BookEntity]):
    service = LimitedBooksService
    backend = TestSQLite


class TestFixedRecords(BaseTestDataS[FixedEntity]):
    service = FixedService
    backend = TestSQLite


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
