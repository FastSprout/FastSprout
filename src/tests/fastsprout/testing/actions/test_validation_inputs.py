"""Check generated missing, null and incompatible field inputs."""

from unittest.mock import patch

from fastsprout.core import UUID, BaseSchema, Field, uuid4
from fastsprout.testing.actions.validation_inputs import check_inputs
from fastsprout.testing.core import pytest
from tests.fastsprout.actions.service.datas.common import MemoryRecordEntity

from .entities import BookEntity


class InputSchema(BaseSchema):
    title: Field[str] = Field(alias="book-title")
    tags: Field[list[str]] = Field(default_factory=list)
    subtitle: Field[str | None] = Field(default=None)
    owner: Field[UUID]
    quantity: Field[int] = Field(ge=0)


class ExtraInputSchema(BaseSchema):
    model_config = BaseSchema.model_config | {"extra": "allow"}
    value: Field[object]


def test_checks_schema_fields_and_aliases() -> None:
    # given
    schema = InputSchema.model_validate(
        {"book-title": "Dune", "owner": uuid4(), "quantity": 0}
    )

    # when
    check_inputs(schema)


def test_checks_entity_fields() -> None:
    # given
    entity = BookEntity(title="Dune")

    # when
    check_inputs(entity)


def test_accepts_unrestricted_fields_and_extra_keyword_arguments() -> None:
    # given
    schema = ExtraInputSchema(value=None)

    # when
    check_inputs(schema)


def test_skips_dataclass_without_runtime_validation() -> None:
    # given
    entity = MemoryRecordEntity(name="Dune")

    # when
    with pytest.raises(pytest.skip.Exception, match="does not validate"):
        check_inputs(entity)


def test_rejects_validator_accepting_missing_fields() -> None:
    # given
    schema = InputSchema.model_validate(
        {"book-title": "Dune", "owner": uuid4(), "quantity": 0}
    )

    # when
    with (
        patch.object(InputSchema, "model_validate", return_value=schema),
        pytest.raises(AssertionError, match="accepted an invalid input"),
    ):
        check_inputs(schema)
