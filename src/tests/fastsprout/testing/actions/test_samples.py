"""Synthetic entity generation for reusable DataS tests."""

from inspect import signature
from typing import Annotated, Literal, get_args
from unittest.mock import patch
from uuid import uuid4

import fastsprout.testing.actions.samples as samples
from fastsprout.core import (
    UUID,
    Decimal,
    FastSproutError,
    Field,
    ReadField,
    dataclass,
)
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.data.entity import Entitieable
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.actions.samples import (
    bound_cases,
    equality_cases,
    generate,
    generate_many,
)
from fastsprout.testing.core import pytest
from tests.fastsprout.testing.actions.entities import (
    BookEntity,
    ConstrainedEntity,
)


class AliasedEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    amount: Field[Decimal] = Field(
        default=Decimal("2"), alias="unit_price", ge=1, le=3
    )


class LabeledEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    label: Field[str]
    owner: Field[UUID]


class NumberedEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    quantity: Field[int]


class ExclusiveDecimalEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    amount: Field[Decimal | None] = Field(default=None, gt=1, lt=3)


@dataclass
class FixedEntity(Entitieable[UUID, None]):
    id: ReadField[UUID] = ReadField(default_factory=uuid4)
    name: Literal["fixed"] = "fixed"


@dataclass
class FixedIdEntity(Entitieable[int, None]):
    id: ReadField[int] = ReadField(default=1)


def test_generate_constrained_entity_and_update() -> None:
    original = generate(ConstrainedEntity)
    updated = generate(ConstrainedEntity, original)
    assert isinstance(original.id, UUID)
    assert original.id == updated.id
    assert original != updated
    assert 3 <= len(original.name) <= 10
    assert 1 <= original.quantity <= 3


def test_generate_batch_with_distinct_identifiers() -> None:
    entities = generate_many(ConstrainedEntity)
    assert len(entities) == 2
    assert entities[0].id != entities[1].id
    assert all(1 <= entity.quantity <= 3 for entity in entities)
    assert any(entity.quantity != 2 for entity in entities)


def test_impossible_update_explains_override() -> None:
    with pytest.raises(FastSproutError, match="override the fixture"):
        generate(FixedEntity, FixedEntity())


def test_impossible_batch_explains_override() -> None:
    with pytest.raises(FastSproutError, match="bulk_entities"):
        generate_many(FixedIdEntity)


def test_infer_entity_from_generic_and_inherited_classes() -> None:
    class Shared[E: Entitieable](BaseTestDataS[E]): ...

    class Books(Shared[BookEntity]): ...

    class Derived(Books): ...

    class Override(BaseTestDataS[BookEntity]):
        entity_type = BookEntity

    assert Books.entity_model() is BookEntity
    assert Derived.entity_model() is BookEntity
    assert Override.entity_model() is BookEntity
    with pytest.raises(FastSproutError, match="BaseTestDataS\\[Entity\\]"):
        BaseTestDataS.entity_model()


@pytest.mark.asyncio
async def test_numeric_boundaries_select_the_expected_entities() -> None:
    entities = [
        ConstrainedEntity(name="abc", quantity=value) for value in (1, 2, 3)
    ]
    cases = list(bound_cases(entities))
    assert len(cases) == 9
    assert [[item.quantity for item in matching] for _, matching in cases] == [
        [1],
        [1, 2, 3],
        [1],
        [2],
        [2, 3],
        [1, 2],
        [3],
        [3],
        [1, 2, 3],
    ]
    for predicate, matching in cases:
        assert [
            entity for entity in entities if await predicate(entity)
        ] == matching


def test_entities_without_numeric_boundaries_have_no_cases() -> None:
    assert list(bound_cases([])) == []
    assert list(bound_cases([BookEntity(title="Dune")])) == []


@pytest.mark.asyncio
async def test_equality_cases_cover_text_and_uuid() -> None:
    owners = [uuid4(), uuid4()]
    entities = [
        LabeledEntity(label=label, owner=owner)
        for label, owner in zip(("Dune", "Foundation"), owners, strict=True)
    ]
    cases = list(equality_cases(entities))
    assert len(cases) == 4
    assert {predicate.name for predicate, _ in cases} == {"label", "owner"}
    for predicate, matching in cases:
        assert len(matching) == 1
        assert [item for item in entities if await predicate(item)] == matching
    assert list(equality_cases([])) == []


@pytest.mark.asyncio
async def test_numeric_cases_do_not_require_field_constraints() -> None:
    entities = [NumberedEntity(quantity=1), NumberedEntity(quantity=3)]
    cases = list(bound_cases(entities))
    assert len(cases) == 6
    for predicate, matching in cases:
        assert [item for item in entities if await predicate(item)] == matching


@pytest.mark.asyncio
async def test_numeric_boundaries_use_the_entity_field_not_the_alias() -> None:
    entities = generate_many(AliasedEntity)
    original = generate(AliasedEntity)
    updated = generate(AliasedEntity, original)
    assert original.amount != updated.amount
    assert all(
        Decimal("1") <= entity.amount <= Decimal("3") for entity in entities
    )
    cases = list(bound_cases(entities))
    bounds = {Decimal("1"), Decimal("3"), *(item.amount for item in entities)}
    assert len(cases) == 3 * len(bounds)
    for predicate, matching in cases:
        assert predicate.name == "amount"
        assert [
            entity for entity in entities if await predicate(entity)
        ] == matching


def test_unavailable_model_metadata_keeps_the_field_name() -> None:
    with patch.object(FixedEntity, "__pydantic_fields__", None, create=True):
        assert samples.field_name(FixedEntity, "name") == "name"


@pytest.mark.parametrize("batch", [False, True])
def test_arithmetic_generation_errors_explain_how_to_override(
    batch: bool,
) -> None:
    with (
        patch.object(samples, "find", side_effect=ArithmeticError("invalid")),
        pytest.raises(FastSproutError, match="override"),
    ):
        if batch:
            generate_many(ConstrainedEntity)
        else:
            generate(ConstrainedEntity)


def test_decimal_strategies_respect_available_bounds() -> None:
    annotation = signature(AliasedEntity).parameters["unit_price"].annotation
    _, lower, upper = get_args(annotation)
    assert samples.bounded_decimal(Annotated[Decimal, lower]) is not None
    assert samples.bounded_decimal(Annotated[Decimal, upper]) is not None
    assert samples.bounded_decimal(Decimal) is None
    assert samples.bounded_decimal(Annotated[Decimal, "metadata"]) is None

    class StrictBound:
        gt = 0

    class LimitedDigits:
        max_digits = 4

    assert (
        samples.bounded_decimal(Annotated[Decimal, StrictBound()]) is not None
    )
    assert (
        samples.bounded_decimal(Annotated[Decimal, lower, LimitedDigits()])
        is None
    )


def test_generates_optional_decimal_with_exclusive_bounds() -> None:
    # when
    entity = generate(ExclusiveDecimalEntity)

    # then
    assert entity.amount is not None
    assert Decimal("1") < entity.amount < Decimal("3")
