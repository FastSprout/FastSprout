"""Synthetic entity generation for reusable DataS tests."""

from typing import Literal
from uuid import uuid4

from fastsprout.core import UUID, FastSproutError, Field, ReadField, dataclass
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.data.entity import Entitieable
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.actions.samples import generate, generate_many
from fastsprout.testing.core import pytest
from tests.fastsprout.testing.actions.entities import BookEntity


class ConstrainedEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    name: Field[str] = Field(min_length=3, max_length=10)
    quantity: Field[int] = Field(ge=1, le=3)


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
