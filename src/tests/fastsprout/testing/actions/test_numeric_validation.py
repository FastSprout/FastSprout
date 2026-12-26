"""Check generated numeric field boundaries."""

from math import inf, nextafter
from typing import Literal
from unittest.mock import patch

import fastsprout.testing.actions.validation as validation
from fastsprout.core import BaseSchema, Decimal, FastSproutError, Field
from fastsprout.core.fields.field import FieldConstraints
from fastsprout.testing.actions.validation import check_numbers, number_cases
from fastsprout.testing.core import pytest
from fastsprout.testing.core.properties import NoSuchExample

from .entities import BookEntity


class NumberSchema(BaseSchema):
    exclusive_min: Field[int] = Field(gt=1, alias="exclusive-min")
    inclusive_min: Field[int] = Field(ge=1)
    exclusive_max: Field[float] = Field(lt=3)
    inclusive_max: Field[Decimal] = Field(le=3)


class RestrictedNumberSchema(BaseSchema):
    value: Field[Literal[0, 2]] = Field(ge=1)


class FloatSchema(BaseSchema):
    value: Field[float] = Field(ge=1, le=2)


class FractionalDecimalSchema(BaseSchema):
    value: Field[Decimal] = Field(ge=0.1, le=0.3)
    strict: Field[Decimal] = Field(gt=0.1, lt=0.3)


def test_automatic_cases_cover_declared_field_constraints() -> None:
    # given
    tested = {name for name, _ in validation.LENGTH_LIMITS} | {
        name for name, _, _ in validation.NUMBER_LIMITS
    }

    # then
    assert tested == FieldConstraints.__optional_keys__ - {"alias"}


def test_checks_numeric_limits_and_aliases() -> None:
    # given
    model = NumberSchema(
        **{"exclusive-min": 2},
        inclusive_min=1,
        exclusive_max=2.0,
        inclusive_max=Decimal("3"),
    )

    # when
    cases = list(number_cases(NumberSchema))
    check_numbers(model)

    # then
    assert len(cases) == 10
    assert ("exclusive-min", 1, "greater_than", False) in cases
    assert ("inclusive_min", 1, "greater_than_equal", True) in cases
    assert ("inclusive_min", 0, "greater_than_equal", False) in cases
    assert ("exclusive_max", 3.0, "less_than", False) in cases
    assert ("inclusive_max", Decimal("3"), "less_than_equal", True) in cases
    assert (
        "inclusive_max",
        Decimal("3").next_plus(),
        "less_than_equal",
        False,
    ) in cases


def test_detects_accepted_invalid_numeric_values() -> None:
    # given
    model = NumberSchema(
        **{"exclusive-min": 2},
        inclusive_min=1,
        exclusive_max=2.0,
        inclusive_max=Decimal("3"),
    )

    # when
    with (
        patch.object(NumberSchema, "model_validate", return_value=model),
        pytest.raises(AssertionError, match="accepted an invalid number"),
    ):
        check_numbers(model)


def test_checks_restricted_numeric_type() -> None:
    # given
    model = RestrictedNumberSchema(value=2)

    # when
    cases = list(number_cases(RestrictedNumberSchema))
    check_numbers(model)

    # then
    assert cases == [("value", 0, "greater_than_equal", False)]


def test_checks_adjacent_float_values() -> None:
    # given
    model = FloatSchema(value=1.5)

    # when
    cases = list(number_cases(FloatSchema))
    check_numbers(model)

    # then
    assert ("value", nextafter(1.0, -inf), "greater_than_equal", False) in cases
    assert ("value", nextafter(2.0, inf), "less_than_equal", False) in cases


def test_checks_decimal_values_against_fractional_limits() -> None:
    # given
    model = FractionalDecimalSchema(value=Decimal("0.2"), strict=Decimal("0.2"))

    # when
    cases = list(number_cases(FractionalDecimalSchema))
    check_numbers(model)

    # then
    assert ("value", Decimal("0.1"), "greater_than_equal", True) in cases
    assert ("value", Decimal("0.3"), "less_than_equal", True) in cases
    assert ("strict", Decimal("0.1"), "greater_than", False) in cases
    assert ("strict", Decimal("0.3"), "less_than", False) in cases


def test_skips_numeric_error_for_another_field() -> None:
    # given
    model = NumberSchema(
        **{"exclusive-min": 2},
        inclusive_min=2,
        exclusive_max=2.0,
        inclusive_max=Decimal("3"),
    )
    validate = NumberSchema.model_validate

    def wrong_field(payload: dict[str, object]) -> NumberSchema:
        if payload["exclusive-min"] == 1:
            return validate(payload | {"exclusive-min": 2, "inclusive_min": 0})
        return validate(payload)

    # when
    with (
        patch.object(NumberSchema, "model_validate", side_effect=wrong_field),
        pytest.raises(pytest.skip.Exception, match="Other constraints"),
    ):
        check_numbers(model)


def test_detects_rejected_valid_numeric_boundary() -> None:
    # given
    model = NumberSchema(
        **{"exclusive-min": 2},
        inclusive_min=2,
        exclusive_max=2.0,
        inclusive_max=Decimal("3"),
    )
    validate = NumberSchema.model_validate

    def reject_boundary(payload: dict[str, object]) -> NumberSchema:
        if payload["inclusive_min"] == 1:
            return validate(payload | {"inclusive_min": 0})
        return validate(payload)

    # when
    with (
        patch.object(
            NumberSchema, "model_validate", side_effect=reject_boundary
        ),
        pytest.raises(AssertionError, match="rejected a valid number"),
    ):
        check_numbers(model)


def test_skips_unconstrained_numeric_models() -> None:
    # given
    book = BookEntity(title="Dune")

    # when
    with pytest.raises(pytest.skip.Exception, match="No declared numeric"):
        check_numbers(book)


@pytest.mark.parametrize("error", [NoSuchExample("missing"), ValueError()])
def test_handles_numeric_generation_failure(error: Exception) -> None:
    # when
    with patch("fastsprout.testing.actions.validation.find", side_effect=error):
        expected = (
            pytest.skip.Exception
            if isinstance(error, NoSuchExample)
            else FastSproutError
        )
        with pytest.raises(expected, match="Cannot generate numeric"):
            list(number_cases(NumberSchema))
