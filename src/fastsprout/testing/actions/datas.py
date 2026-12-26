"""Reusable contract tests for data services."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from copy import deepcopy
from functools import partial

import fastsprout.testing.actions.samples as samples
import fastsprout.testing.actions.validation as validation
import fastsprout.testing.actions.validation_inputs as validation_inputs
from fastsprout.actions import DataS, DataSable
from fastsprout.core.exceptions import FastSproutError, FastSproutLookupError
from fastsprout.data import DataR
from fastsprout.data.capabilities.query.predicate import evaluate
from fastsprout.data.entity import Entitieable
from fastsprout.data.types import PredicateCallable
from fastsprout.testing.core import given, pytest

from .consts import ENTITY_ATTRIBUTE
from .filters import check_listing
from .operations import operation_for_test

__all__ = ["BaseTestDataS"]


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
        entity = samples.generic_model(cls, BaseTestDataS)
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
        if self.sample is not None:
            return deepcopy(self.sample)
        return samples.generate(self.entity_model())

    @given("an updated entity")
    def updated_entity(self, entity: E) -> E:
        if self.updated_sample is not None:
            return deepcopy(self.updated_sample)
        return samples.generate(type(entity), entity)

    @given("an isolated data service")
    async def data_service(self, entity: E) -> AsyncIterator[DataS[E]]:
        async with type(self).backend(type(entity)):
            yield self.service()

    @pytest.fixture(autouse=True)
    def enabled_operation(
        self, request: pytest.FixtureRequest, data_service: DataS[E]
    ) -> None:
        name = request.node.name.partition("[")[0]
        op = operation_for_test(name) if name in vars(BaseTestDataS) else None
        if op is not None and op not in data_service.operations:
            pytest.skip(f"DataS operation {op!r} is disabled")

    @given("a data service for test setup and verification")
    def reference_service(self, data_service: DataS[E]) -> DataS[E]:
        return DataS(data_service.entity)

    async def test_field_lengths(self, entity: E) -> None:
        validation.check_lengths(entity)

    async def test_field_numbers(self, entity: E) -> None:
        validation.check_numbers(entity)

    async def test_field_inputs(self, entity: E) -> None:
        validation_inputs.check_inputs(entity)

    async def test_create_entity(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        entity: E,
    ) -> None:
        assert await data_service.create(entity) == entity
        assert await reference_service.get(entity.id) == entity

    async def test_get_created_entity(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        entity: E,
    ) -> None:
        assert await data_service.get(entity.id) is None
        await reference_service.create(entity)
        assert await data_service.get(entity.id) == entity

    async def test_created_entity_exists(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        entity: E,
    ) -> None:
        await reference_service.create(entity)
        assert await data_service.exists(entity.id)

    async def test_created_entity_is_counted(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        entity: E,
    ) -> None:
        count = await data_service.count()
        await reference_service.create(entity)
        assert await data_service.count() == count + 1

    async def test_created_entity_is_listed(
        self,
        data_service: DataS[E],
        reference_service: DataS[E],
        entity: E,
    ) -> None:
        await check_listing(data_service, reference_service, entity)

    async def test_find_all_selected_entity(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        bulk_entities: list[E],
    ) -> None:
        async with DataR() as datar:
            for entity in bulk_entities:
                await reference_service.create(entity, datar=datar)
            selected = bulk_entities[0]
            query = datar.ability(type(selected)).query_for(type(selected))
            predicate = type(selected).id.eq(selected.id)
            predicates: tuple[PredicateCallable[E], ...] = (
                predicate,
                lambda item: item.id == selected.id,
                partial(evaluate, predicate),
            )
            read_schema = data_service.read_schema
            for condition, matching in (
                *((condition, [selected]) for condition in predicates),
                *samples.bound_cases(bulk_entities, read_schema),
                *samples.equality_cases(bulk_entities, read_schema),
            ):
                result = await data_service.find_all(
                    query.copy().where(condition), datar=datar
                )
                expected_ids = {item.id for item in matching}
                assert {item.id for item in result} == expected_ids

    async def test_update_created_entity(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        entity: E,
        updated_entity: E,
    ) -> None:
        with pytest.raises(FastSproutLookupError):
            await data_service.update(updated_entity)
        await reference_service.create(entity)
        assert updated_entity.id == entity.id
        assert updated_entity != entity
        assert await data_service.update(updated_entity) == updated_entity
        assert await reference_service.get(entity.id) == updated_entity

    async def test_patch_created_entity(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        entity: E,
        updated_entity: E,
    ) -> None:
        with pytest.raises(FastSproutLookupError):
            await data_service.patch(entity.id, updated_entity)
        await reference_service.create(entity)
        assert updated_entity.id == entity.id
        assert updated_entity != entity
        patched = await data_service.patch(entity.id, updated_entity)
        assert patched == updated_entity
        assert await reference_service.get(entity.id) == updated_entity

    async def test_upsert_entity(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        entity: E,
        updated_entity: E,
    ) -> None:
        assert updated_entity.id == entity.id
        assert updated_entity != entity
        assert await data_service.upsert(entity) == entity
        assert await data_service.upsert(updated_entity) == updated_entity
        assert await reference_service.get(entity.id) == updated_entity

    async def test_delete_created_entity(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        entity: E,
    ) -> None:
        assert await data_service.delete(entity.id) == 0
        await reference_service.create(entity)
        assert await data_service.delete(entity.id) == 1
        assert await reference_service.get(entity.id) is None

    @given("entities for batch operations")
    def bulk_entities(self) -> list[E]:
        return samples.generate_many(self.entity_model())

    @given("updated entities for batch operations")
    def bulk_updated_entities(self, bulk_entities: list[E]) -> list[E]:
        return [samples.generate(type(item), item) for item in bulk_entities]

    async def test_bulk_create(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        bulk_entities: list[E],
    ) -> None:
        samples.check_distinct(bulk_entities)
        count = await reference_service.count()
        created = await data_service.bulk_create(bulk_entities).to_list()
        assert created == bulk_entities
        assert await reference_service.count() == count + len(bulk_entities)

    async def test_bulk_update(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        bulk_entities: list[E],
        bulk_updated_entities: list[E],
    ) -> None:
        samples.check_bulk_samples(bulk_entities, bulk_updated_entities)
        await reference_service.bulk_create(bulk_entities).to_list()
        updated = bulk_updated_entities
        assert await data_service.bulk_update(updated).to_list() == updated
        for expected in bulk_updated_entities:
            assert await reference_service.get(expected.id) == expected

    async def test_bulk_patch(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        bulk_entities: list[E],
        bulk_updated_entities: list[E],
    ) -> None:
        samples.check_bulk_samples(bulk_entities, bulk_updated_entities)
        await reference_service.bulk_create(bulk_entities).to_list()
        patches = [(item.id, item) for item in bulk_updated_entities]
        assert (
            await data_service.bulk_patch(patches).to_list()
            == bulk_updated_entities
        )
        for expected in bulk_updated_entities:
            assert await reference_service.get(expected.id) == expected

    async def test_bulk_upsert(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        bulk_entities: list[E],
        bulk_updated_entities: list[E],
    ) -> None:
        samples.check_bulk_samples(bulk_entities, bulk_updated_entities)
        inserted = await data_service.bulk_upsert(bulk_entities).to_list()
        assert inserted == bulk_entities
        updated = bulk_updated_entities
        assert await data_service.bulk_upsert(updated).to_list() == updated
        for expected in bulk_updated_entities:
            assert await reference_service.get(expected.id) == expected

    async def test_bulk_delete(
        self,
        data_service: DataSable[E],
        reference_service: DataS[E],
        bulk_entities: list[E],
    ) -> None:
        samples.check_distinct(bulk_entities)
        created = await reference_service.bulk_create(bulk_entities).to_list()
        identifiers = [item.id for item in created]
        assert await data_service.bulk_delete(identifiers) == len(identifiers)
        for item in created:
            assert await reference_service.get(item.id) is None
