"""Share request signatures and input conversion across interfaces."""

from collections.abc import Mapping
from inspect import Parameter, Signature
from inspect import signature as native_signature
from types import UnionType
from typing import Union, get_args, get_origin

from pydantic import BaseModel
from pydantic_core import from_json

from fastsprout.core import FastSproutError
from fastsprout.core.types.aliases import resolve_alias

from ..declaration import BoundAction

__all__ = [
    "decode",
    "form_json",
    "needs_json",
    "option_type",
    "positional_input",
    "request_model",
]


def option_type(annotation: object) -> object:
    annotation, _, _ = resolve_alias(annotation)
    if get_origin(annotation) in (Union, UnionType):
        members = [arg for arg in get_args(annotation) if arg is not type(None)]
        if len(members) == 1:
            return members[0]
    return annotation


def needs_json(annotation: object) -> bool:
    origin = get_origin(annotation)
    if origin in (Union, UnionType):
        return True
    if origin is list and get_args(annotation):
        return needs_json(get_args(annotation)[0])
    target = origin or annotation
    return isinstance(target, type) and issubclass(target, (BaseModel, Mapping))


def form_json(annotation: object) -> bool:
    """Forms enter the entire list in one field. CLI flags can repeat."""
    return get_origin(option_type(annotation)) is list or needs_json(annotation)


def decode(value: str) -> object:
    try:
        return from_json(value)
    except ValueError:
        # A string branch of a union also accepts unquoted shell text.
        return value


def request_model(
    action: BoundAction, signature: Signature
) -> type[BaseModel] | None:
    parameters = tuple(signature.parameters.values())
    if not parameters:
        return None
    parameter = parameters[0]
    model = parameter.annotation
    if (
        len(parameters) != 1
        or not isinstance(model, type)
        or not issubclass(model, BaseModel)
    ):
        raise FastSproutError(
            f"Action {action.name} expects one Pydantic request model or no input"
        )

    return model


def positional_input(action: BoundAction, parameter: Parameter) -> bool:
    positional = parameter.kind == Parameter.POSITIONAL_ONLY
    if (
        positional
        and next(iter(native_signature(action.action).parameters))
        != parameter.name
    ):
        raise FastSproutError(
            f"Action {action.name} cannot expose a positional-only input after a dependency"
        )

    return positional
