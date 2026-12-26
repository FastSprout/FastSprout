"""Check declared field length constraints with generated values."""

from collections.abc import Callable, Iterator
from inspect import Parameter, signature
from math import inf, isfinite, nextafter
from operator import ge, gt, le, lt
from typing import get_args

from fastsprout.core import Decimal, FastSproutError, Schema, ValidationError
from fastsprout.core.types.identificable import IdentificatableType
from fastsprout.data.entity import Entitieable
from fastsprout.testing.core import pytest
from fastsprout.testing.core.properties import (
    HypothesisException,
    NoSuchExample,
    find,
    sized_sample,
    strategies,
)

from .samples import GENERATION_SETTINGS, field_name

__all__ = [
    "check_lengths",
    "check_numbers",
    "input_name",
    "length_cases",
    "model_payload",
    "model_validator",
    "number_cases",
]

LENGTH_LIMITS = (("min_length", True), ("max_length", False))
NUMBER_LIMITS = (
    ("gt", le, "greater_than"),
    ("ge", lt, "greater_than_equal"),
    ("lt", ge, "less_than"),
    ("le", gt, "less_than_equal"),
)
type Number = int | float | Decimal


def length_cases[I: IdentificatableType, R](
    entity: type[Schema | Entitieable[I, R]],
) -> Iterator[tuple[str, object, bool]]:
    for name, parameter in signature(entity).parameters.items():
        name = input_name(entity, name)
        parts = get_args(parameter.annotation)
        for metadata in parts[1:]:
            for constraint, lower in LENGTH_LIMITS:
                bound: object = getattr(metadata, constraint, None)
                if isinstance(bound, int):
                    yield from cases_for_bound(name, parameter, bound, lower)


def cases_for_bound(
    name: str,
    parameter: Parameter,
    bound: int,
    lower: bool,
) -> Iterator[tuple[str, object, bool]]:
    try:
        annotation = get_args(parameter.annotation)[0]
        strategy = strategies.from_type(annotation)
        valid = sized_sample(annotation, strategy, bound, GENERATION_SETTINGS)
        yield name, valid, True
        invalid_size = bound - 1 if lower else bound + 1
        sizes = (
            (invalid_size, 0) if lower and invalid_size > 0 else (invalid_size,)
        )
        for size in sizes:
            if size >= 0:
                invalid = sized_sample(
                    annotation, strategy, size, GENERATION_SETTINGS
                )
                yield name, invalid, False
    except NoSuchExample:
        pytest.skip(f"Cannot generate length boundary values for {name}")
    except (
        HypothesisException,
        TypeError,
        ValueError,
        ArithmeticError,
    ) as error:
        raise FastSproutError(
            f"Cannot generate length boundary values for {name}; "
            "override the length-constraint test"
        ) from error


def model_validator[I: IdentificatableType, R](
    model: type[Schema | Entitieable[I, R]],
) -> Callable[[dict[str, object]], object]:
    validate: object = getattr(model, "model_validate", None)
    if not callable(validate):
        raise FastSproutError(
            f"{model.__qualname__} does not validate field constraints"
        )
    return validate


def model_payload[I: IdentificatableType, R](
    entity: Schema | Entitieable[I, R],
) -> dict[str, object]:
    model = type(entity)
    return {
        input_name(model, name): getattr(entity, field_name(model, name))
        for name, parameter in signature(model).parameters.items()
        if parameter.kind
        in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY)
        and hasattr(entity, field_name(model, name))
    }


def input_name(model: type[object], name: str) -> str:
    fields: object = getattr(model, "__pydantic_fields__", {})
    if isinstance(fields, dict):
        field: object = fields.get(field_name(model, name))
        alias: object = getattr(field, "alias", None)
        if isinstance(alias, str):
            return alias
    return name


def number_cases[I: IdentificatableType, R](
    entity: type[Schema | Entitieable[I, R]],
) -> Iterator[tuple[str, object, str, bool]]:
    for name, parameter in signature(entity).parameters.items():
        yield from number_parameter_cases(input_name(entity, name), parameter)


def number_parameter_cases(
    name: str, parameter: Parameter
) -> Iterator[tuple[str, object, str, bool]]:
    for metadata in get_args(parameter.annotation)[1:]:
        yield from number_metadata_cases(name, parameter, metadata)


def number_metadata_cases(
    name: str, parameter: Parameter, metadata: object
) -> Iterator[tuple[str, object, str, bool]]:
    for constraint, invalid, error_type in NUMBER_LIMITS:
        bound: object = getattr(metadata, constraint, None)
        if isinstance(bound, (int, float, Decimal)):
            boundary = numeric_boundary(
                get_args(parameter.annotation)[0], bound
            )
            effective_bound = (
                boundary if isinstance(boundary, Decimal) else bound
            )
            if boundary is not None:
                valid = not invalid(boundary, effective_bound)
                yield name, boundary, error_type, valid
                yield from adjacent_cases(
                    name, boundary, constraint, error_type
                )
            yield (
                name,
                invalid_number(parameter, effective_bound, invalid),
                error_type,
                False,
            )


def numeric_boundary(annotation: object, bound: Number) -> Number | None:
    choices = tuple(
        part for part in get_args(annotation) if part is not type(None)
    )
    if len(choices) == 1:
        annotation = choices[0]
    if annotation is Decimal:
        return Decimal(str(bound))
    if annotation is int:
        integer = int(bound)
        return integer if integer == bound else None
    if annotation is float:
        floating = float(bound)
        return floating if floating == bound else None
    return None


def adjacent_number(boundary: Number, *, lower: bool) -> Number | None:
    if isinstance(boundary, Decimal):
        decimal_value = boundary.next_minus() if lower else boundary.next_plus()
        return decimal_value if decimal_value.is_finite() else None
    if isinstance(boundary, float):
        float_value = nextafter(boundary, -inf if lower else inf)
        return float_value if isfinite(float_value) else None
    return boundary - 1 if lower else boundary + 1


def adjacent_cases(
    name: str, boundary: Number, constraint: str, error_type: str
) -> Iterator[tuple[str, object, str, bool]]:
    if constraint in {"ge", "le"}:
        value = adjacent_number(boundary, lower=constraint == "ge")
        if value is not None:
            yield name, value, error_type, False


def invalid_number(
    parameter: Parameter,
    bound: Number,
    compare: Callable[[Number, Number], bool],
) -> object:
    try:
        return find(
            strategies.from_type(get_args(parameter.annotation)[0]),
            lambda value: (
                isinstance(value, (int, float, Decimal))
                and (
                    value.is_finite()
                    if isinstance(value, Decimal)
                    else isfinite(value)
                )
                and compare(value, bound)
            ),
            settings=GENERATION_SETTINGS,
        )
    except NoSuchExample:
        pytest.skip(f"Cannot generate numeric boundary for {parameter.name}")
    except (
        HypothesisException,
        TypeError,
        ValueError,
        ArithmeticError,
    ) as error:
        raise FastSproutError(
            f"Cannot generate numeric boundary for {parameter.name}"
        ) from error


def check_number_error(
    error: ValidationError, name: str, expected: str, valid: bool
) -> None:
    if not any(
        issue["loc"] and issue["loc"][0] == name and issue["type"] == expected
        for issue in error.errors()
    ):
        pytest.skip(f"Other constraints reject a boundary for {name}")
    assert not valid, f"{name} rejected a valid number"


def check_numbers[I: IdentificatableType, R](
    entity: Schema | Entitieable[I, R],
) -> None:
    model = type(entity)
    cases = tuple(number_cases(model))
    if not cases:
        pytest.skip("No declared numeric field constraints")
    validate = model_validator(model)
    payload = model_payload(entity)
    validate(payload)
    for name, value, error_type, valid in cases:
        accepted = True
        try:
            validate(payload | {name: value})
        except ValidationError as error:
            check_number_error(error, name, error_type, valid)
            accepted = False
        assert accepted == valid, f"{name} accepted an invalid number"


def check_error(error: ValidationError, name: str, valid: bool) -> None:
    if not any(
        issue["loc"]
        and issue["loc"][0] == name
        and issue["type"]
        in {
            "string_too_short",
            "string_too_long",
            "bytes_too_short",
            "bytes_too_long",
            "too_short",
            "too_long",
        }
        for issue in error.errors()
    ):
        pytest.skip(f"Other constraints reject a boundary for {name}")
    assert not valid, f"{name} rejected a valid length"


def check_lengths[I: IdentificatableType, R](
    entity: Schema | Entitieable[I, R],
) -> None:
    model = type(entity)
    cases = tuple(length_cases(model))
    if not cases:
        pytest.skip("No declared field length constraints")
    validate = model_validator(model)
    payload = model_payload(entity)
    for name, value, valid in cases:
        try:
            validate(payload | {name: value})
        except ValidationError as error:
            check_error(error, name, valid)
        else:
            assert valid, f"{name} accepted an invalid length"
