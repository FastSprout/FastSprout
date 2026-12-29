"""Check generated length cases for schema constraints."""

from collections.abc import Sized
from typing import Literal
from unittest.mock import patch

from fastsprout.core import (
    UUID,
    BaseSchema,
    FastSproutError,
    Field,
    ReadField,
)
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.testing.actions.validation import (
    check_lengths,
    check_numbers,
    length_cases,
)
from fastsprout.testing.core import pytest

from .entities import BookEntity, ConstrainedEntity


class MessageSchema(BaseSchema):
    text: Field[str] = Field(alias="message", min_length=2, max_length=4)
    tags: Field[list[int]] = Field(min_length=1, max_length=2)


class EmptySchema(BaseSchema):
    text: Field[str] = Field(min_length=0, max_length=0)


class LongSchema(BaseSchema):
    text: Field[str] = Field(min_length=1, max_length=40)
    data: Field[bytes] = Field(min_length=1, max_length=20)
    values: Field[list[int]] = Field(min_length=1, max_length=25)
    note: Field[str | None] = Field(default=None, max_length=40)


class RestrictedSchema(BaseSchema):
    text: Field[Literal["only"]] = Field(min_length=2, max_length=8)


class OptionalSchema(BaseSchema):
    text: Field[str | None] = Field(default=None, min_length=2, max_length=4)
    amount: Field[int | None] = Field(default=None, ge=1, le=3)


class AliasEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    amount: Field[int] = Field(alias="amount-value", ge=1)
    title: Field[str] = Field(alias="display-name", min_length=2, max_length=4)


def test_checks_string_and_list_lengths_using_aliases() -> None:
    # given
    message = MessageSchema(message="abc", tags=[1])

    # when
    cases = list(length_cases(MessageSchema))
    check_lengths(message)

    # then
    assert all(isinstance(value, Sized) for _, value, _ in cases)
    assert [
        (name, len(value), valid)
        for name, value, valid in cases
        if isinstance(value, Sized)
    ] == [
        ("message", 2, True),
        ("message", 1, False),
        ("message", 0, False),
        ("message", 4, True),
        ("message", 5, False),
        ("tags", 1, True),
        ("tags", 0, False),
        ("tags", 2, True),
        ("tags", 3, False),
    ]


def test_zero_length_has_no_impossible_negative_case() -> None:
    # given
    message = EmptySchema(text="")

    # when
    cases = list(length_cases(EmptySchema))
    check_lengths(message)

    # then
    assert all(isinstance(value, Sized) for _, value, _ in cases)
    assert [
        (len(value), valid)
        for _, value, valid in cases
        if isinstance(value, Sized)
    ] == [
        (0, True),
        (0, True),
        (1, False),
    ]


def test_generates_long_string_bytes_and_collection_boundaries() -> None:
    # given
    model = LongSchema(text="a", data=b"a", values=[1])

    # when
    cases = list(length_cases(LongSchema))
    check_lengths(model)

    # then
    assert any(
        name == "text" and len(value) == 40 and valid
        for name, value, valid in cases
        if isinstance(value, Sized)
    )
    assert any(
        name == "data" and len(value) == 20 and valid
        for name, value, valid in cases
        if isinstance(value, Sized)
    )
    assert any(
        name == "values" and len(value) == 25 and valid
        for name, value, valid in cases
        if isinstance(value, Sized)
    )


def test_validates_entity_constraints() -> None:
    # given
    entity = ConstrainedEntity(name="abc")

    # when
    check_lengths(entity)
    check_numbers(entity)


def test_validates_sql_entity_with_non_identifier_aliases() -> None:
    # given
    entity = AliasEntity.model_validate(
        {"amount-value": 2, "display-name": "abc"}
    )

    # when
    check_lengths(entity)
    check_numbers(entity)


def test_checks_optional_fields_with_none_sample() -> None:
    # given
    model = OptionalSchema()

    # when
    check_lengths(model)
    check_numbers(model)


def test_accepts_constraints_narrowed_by_type() -> None:
    # given
    model = RestrictedSchema(text="only")

    # when
    with pytest.raises(pytest.skip.Exception, match="Cannot generate length"):
        check_lengths(model)


def test_rejects_validator_that_accepts_invalid_lengths() -> None:
    # given
    message = MessageSchema(message="abc", tags=[1])

    # when
    with (
        patch.object(MessageSchema, "model_validate", return_value=message),
        pytest.raises(AssertionError, match="accepted an invalid length"),
    ):
        check_lengths(message)


def test_skips_unconstrained_models() -> None:
    # given
    book = BookEntity(title="Dune")

    # when
    with pytest.raises(pytest.skip.Exception, match="No declared field length"):
        check_lengths(book)


def test_missing_validator_is_reported() -> None:
    # given
    message = MessageSchema(message="abc", tags=[1])

    # when
    with (
        patch.object(MessageSchema, "model_validate", None),
        pytest.raises(FastSproutError, match="does not validate"),
    ):
        check_lengths(message)


def test_reports_when_boundary_generation_fails() -> None:
    # when
    with (
        patch(
            "fastsprout.testing.actions.validation.sized_sample",
            side_effect=ValueError,
        ),
        pytest.raises(FastSproutError, match="Cannot generate length boundary"),
    ):
        list(length_cases(MessageSchema))


def test_reports_rejected_valid_boundary() -> None:
    # given
    message = MessageSchema(message="abc", tags=[1])
    validate = MessageSchema.model_validate

    # when
    with (
        patch.object(
            MessageSchema,
            "model_validate",
            side_effect=lambda _: validate({"message": "", "tags": [1]}),
        ),
        pytest.raises(AssertionError, match="rejected a valid length"),
    ):
        check_lengths(message)


def test_skips_boundary_rejected_by_other_constraints() -> None:
    # given
    message = MessageSchema(message="abc", tags=[1])
    validate = MessageSchema.model_validate

    # when
    with (
        patch.object(
            MessageSchema,
            "model_validate",
            side_effect=lambda _: validate({"message": "ab", "tags": []}),
        ),
        pytest.raises(pytest.skip.Exception, match="Other constraints"),
    ):
        check_lengths(message)


def test_requires_error_for_tested_field() -> None:
    # given
    message = MessageSchema(message="abc", tags=[1])
    validate = MessageSchema.model_validate

    def wrong_field(payload: dict[str, object]) -> MessageSchema:
        if isinstance(payload["message"], str) and len(payload["message"]) < 2:
            return validate({"message": "ab", "tags": []})
        return validate(payload)

    # when
    with (
        patch.object(MessageSchema, "model_validate", side_effect=wrong_field),
        pytest.raises(pytest.skip.Exception, match="Other constraints"),
    ):
        check_lengths(message)
