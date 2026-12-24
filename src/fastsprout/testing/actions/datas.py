"""Reusable contract tests for data services."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from copy import deepcopy

from fastsprout.actions import DataS, DataSable
from fastsprout.core import FastSproutError
from fastsprout.data.entity import Entitieable
from fastsprout.testing.core import given, pytest

from .samples import generate, generate_many, generic_model

__all__ = ["BaseTestDataS"]

ENTITY_ATTRIBUTE = "entity_type"


def check_bulk_samples[E: Entitieable](
    entities: list[E], updates: list[E]
) -> None:
    assert len({item.id for item in entities}) == len(entities) >= 2
    assert [item.id for item in entities] == [item.id for item in updates]
    assert all(
        before != after for before, after in zip(entities, updates, strict=True)
    )


@pytest.mark.asyncio
class BaseTestDataS[E: Entitieable]:
    """Check data service operations with synthetic samples and a chosen backend."""

    service: type[DataS[E]]
    backend: Callable[[type[E]], AbstractAsyncContextManager[object]]
    entity_type: type[E]
    sample: E | None = None
    updated_sample: E | None = None

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        if ENTITY_ATTRIBUTE in vars(cls):
            return
        entity = generic_model(cls, BaseTestDataS)
        if entity is not None and issubclass(entity, Entitieable):
            setattr(cls, ENTITY_ATTRIBUTE, entity)

    @classmethod
    def entity_model(cls) -> type[E]:
        try:
            return cls.entity_type
        except AttributeError as error:
            raise FastSproutError(
                "Specify the entity in BaseTestDataS[Entity]"
            ) from error

    @given("an entity")
    def entity(self) -> E:
        return (
            deepcopy(self.sample)
            if self.sample is not None
            else generate(self.entity_model())
        )

    @given("an updated entity")
    def updated_entity(self, entity: E) -> E:
        return (
            deepcopy(self.updated_sample)
            if self.updated_sample is not None
            else generate(type(entity), entity)
        )

    @given("an isolated data service")
    async def data_service(self, entity: E) -> AsyncIterator[DataS[E]]:
        async with type(self).backend(type(entity)):
            yield self.service()

    async def test_get_created_entity(
        self, data_service: DataSable[E], entity: E
    ) -> None:
        created_entity = await data_service.create(entity)
        result = await data_service.get(created_entity.id)
        assert result is not None
        assert result.id == created_entity.id

    async def test_created_entity_exists(
        self, data_service: DataSable[E], entity: E
    ) -> None:
        created_entity = await data_service.create(entity)
        assert await data_service.exists(created_entity.id)

    async def test_created_entity_is_counted(
        self, data_service: DataSable[E], entity: E
    ) -> None:
        count = await data_service.count()
        await data_service.create(entity)
        assert await data_service.count() == count + 1

    async def test_created_entity_is_listed(
        self, data_service: DataSable[E], entity: E
    ) -> None:
        created_entity = await data_service.create(entity)
        page = await data_service.list()
        assert any(item.id == created_entity.id for item in page.items)

    async def test_update_created_entity(
        self, data_service: DataSable[E], entity: E, updated_entity: E
    ) -> None:
        created_entity = await data_service.create(entity)
        assert updated_entity.id == created_entity.id
        assert updated_entity != created_entity
        updated = await data_service.update(updated_entity)
        assert updated == updated_entity
        assert await data_service.get(created_entity.id) == updated_entity

    async def test_patch_created_entity(
        self, data_service: DataSable[E], entity: E, updated_entity: E
    ) -> None:
        created = await data_service.create(entity)
        assert updated_entity.id == created.id
        assert updated_entity != created
        assert (
            await data_service.patch(created.id, updated_entity)
            == updated_entity
        )
        assert await data_service.get(created.id) == updated_entity

    async def test_upsert_entity(
        self, data_service: DataSable[E], entity: E, updated_entity: E
    ) -> None:
        assert updated_entity.id == entity.id
        assert updated_entity != entity
        assert await data_service.upsert(entity) == entity
        assert await data_service.upsert(updated_entity) == updated_entity
        assert await data_service.get(entity.id) == updated_entity

    async def test_delete_created_entity(
        self, data_service: DataSable[E], entity: E
    ) -> None:
        created_entity = await data_service.create(entity)
        assert await data_service.delete(created_entity.id) == 1
        assert await data_service.get(created_entity.id) is None

    @given("entities for batch operations")
    def bulk_entities(self) -> list[E]:
        return generate_many(self.entity_model())

    @given("updated entities for batch operations")
    def bulk_updated_entities(self, bulk_entities: list[E]) -> list[E]:
        return [generate(type(entity), entity) for entity in bulk_entities]

    async def test_bulk_create(
        self, data_service: DataSable[E], bulk_entities: list[E]
    ) -> None:
        assert (
            len({item.id for item in bulk_entities}) == len(bulk_entities) >= 2
        )
        count = await data_service.count()
        created = await data_service.bulk_create(bulk_entities).to_list()
        assert created == bulk_entities
        assert await data_service.count() == count + len(bulk_entities)

    async def test_bulk_update(
        self,
        data_service: DataSable[E],
        bulk_entities: list[E],
        bulk_updated_entities: list[E],
    ) -> None:
        check_bulk_samples(bulk_entities, bulk_updated_entities)
        await data_service.bulk_create(bulk_entities).to_list()
        updated = await data_service.bulk_update(
            bulk_updated_entities
        ).to_list()
        assert updated == bulk_updated_entities
        for expected in bulk_updated_entities:
            assert await data_service.get(expected.id) == expected

    async def test_bulk_patch(
        self,
        data_service: DataSable[E],
        bulk_entities: list[E],
        bulk_updated_entities: list[E],
    ) -> None:
        check_bulk_samples(bulk_entities, bulk_updated_entities)
        await data_service.bulk_create(bulk_entities).to_list()
        updated = await data_service.bulk_patch(
            [(item.id, item) for item in bulk_updated_entities]
        ).to_list()
        assert updated == bulk_updated_entities
        for expected in bulk_updated_entities:
            assert await data_service.get(expected.id) == expected

    async def test_bulk_upsert(
        self,
        data_service: DataSable[E],
        bulk_entities: list[E],
        bulk_updated_entities: list[E],
    ) -> None:
        check_bulk_samples(bulk_entities, bulk_updated_entities)
        inserted = await data_service.bulk_upsert(bulk_entities).to_list()
        assert inserted == bulk_entities
        updated = await data_service.bulk_upsert(
            bulk_updated_entities
        ).to_list()
        assert updated == bulk_updated_entities
        for expected in bulk_updated_entities:
            assert await data_service.get(expected.id) == expected

    async def test_bulk_delete(
        self, data_service: DataSable[E], bulk_entities: list[E]
    ) -> None:
        assert (
            len({item.id for item in bulk_entities}) == len(bulk_entities) >= 2
        )
        created = await data_service.bulk_create(bulk_entities).to_list()
        assert await data_service.bulk_delete(
            [item.id for item in created]
        ) == len(bulk_entities)
        for item in created:
            assert await data_service.get(item.id) is None
