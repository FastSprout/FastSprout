"""Check required fields and input types against a valid model sample."""

from collections.abc import Callable
from inspect import Parameter, signature
from typing import Annotated, get_args, get_origin

from fastsprout.core import Schema, ValidationError
from fastsprout.core.types.identificable import IdentificatableType
from fastsprout.data.entity import Entitieable
from fastsprout.testing.core import pytest

from .validation import input_name, model_payload, model_validator

__all__ = ["accepts_none", "check_inputs"]


def accepts_none(annotation: object) -> bool:
    if get_origin(annotation) is Annotated:
        return accepts_none(get_args(annotation)[0])
    return annotation is type(None) or type(None) in get_args(annotation)


def check_inputs[I: IdentificatableType, R](
    entity: Schema | Entitieable[I, R],
) -> None:
    model = type(entity)
    if not callable(getattr(model, "model_validate", None)):
        pytest.skip(f"{model.__qualname__} does not validate field inputs")
    validate = model_validator(model)
    payload = model_payload(entity)
    validate(payload)
    for parameter in signature(model).parameters.values():
        if parameter.kind not in (
            Parameter.POSITIONAL_OR_KEYWORD,
            Parameter.KEYWORD_ONLY,
        ):
            continue
        check_parameter(
            validate, payload, parameter, input_name(model, parameter.name)
        )


def check_parameter(
    validate: Callable[[dict[str, object]], object],
    payload: dict[str, object],
    parameter: Parameter,
    name: str,
) -> None:
    if parameter.default is Parameter.empty:
        missing = payload.copy()
        missing.pop(name, None)
        expect_error(validate, missing, name)
    if parameter.annotation is object:
        return
    if accepts_none(parameter.annotation):
        validate(payload | {name: None})
    else:
        expect_error(validate, payload | {name: None}, name)
    expect_error(validate, payload | {name: object()}, name)


def expect_error(
    validate: Callable[[dict[str, object]], object],
    payload: dict[str, object],
    name: str,
) -> None:
    accepted = False
    try:
        validate(payload)
    except ValidationError as error:
        assert any(
            issue["loc"] and issue["loc"][0] == name for issue in error.errors()
        )
    else:
        accepted = True
    assert not accepted, f"{name} accepted an invalid input"
