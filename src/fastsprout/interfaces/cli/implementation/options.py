"""Expose Pydantic request fields as Typer options."""

from collections.abc import Callable, Mapping
from functools import partial
from inspect import Parameter, Signature
from inspect import signature as native_signature
from types import UnionType
from typing import Union, get_args, get_origin

import typer
from pydantic import BaseModel, ValidationError
from pydantic.fields import FieldInfo
from pydantic_core import from_json

from fastsprout.core import FastSproutError
from fastsprout.core.types.aliases import resolve_alias

from ...common import BoundAction
from ...common.implementation.contract import publish_signature
from ..declaration import CliUsageError

__all__ = ["callback"]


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


def decode(value: str) -> object:
    try:
        return from_json(value)
    except ValueError:
        # A string branch of a union also accepts unquoted shell text.
        return value


def option(name: str, field: FieldInfo, nested: bool) -> Parameter:
    default = ... if field.is_required() else None
    return Parameter(
        name,
        Parameter.KEYWORD_ONLY,
        annotation=str if nested else field.annotation,
        default=typer.Option(
            default,
            help=field.description,
            show_default=False,
            metavar="JSON" if nested else None,
        ),
    )


def request_options(model: type[BaseModel]) -> tuple[Signature, set[str]]:
    parameters = []
    json_fields: set[str] = set()
    for name, field in model.model_fields.items():
        annotation = option_type(field.annotation)
        negative = f"no_{name}"
        if annotation is bool and negative in model.model_fields:
            flag = negative.replace("_", "-")
            raise FastSproutError(
                f"{model.__name__}: --{flag} conflicts between {name} and {negative}"
            )
        nested = needs_json(annotation)
        if nested:
            json_fields.add(name)
        parameters.append(option(name, field, nested))
    return Signature(parameters), json_fields


def validate(
    model: type[BaseModel], values: dict[str, object], json_fields: set[str]
) -> BaseModel:
    try:
        return model.model_validate(
            {
                name: decode(value)
                if name in json_fields and isinstance(value, str)
                else value
                for name, value in values.items()
                if value is not None
            },
            by_name=True,
        )
    except ValidationError as error:
        messages = [
            f"--{'/'.join(map(str, issue['loc'])).replace('_', '-')}: {issue['msg']}"
            for issue in error.errors(include_input=False, include_url=False)
        ]
        raise CliUsageError("\n".join(messages)) from error


def callback(
    action: BoundAction, signature: Signature
) -> Callable[..., object]:
    parameters = tuple(signature.parameters.values())
    if not parameters:
        return lambda: action.action
    parameter = parameters[0]
    model = parameter.annotation
    if (
        len(parameters) != 1
        or not isinstance(model, type)
        or not issubclass(model, BaseModel)
    ):
        raise FastSproutError(
            f"CLI action {action.name} expects one Pydantic request model or no input"
        )

    positional = positional_input(action, parameter)
    options, json_fields = request_options(model)

    def parse(**values: object) -> Callable[[], object]:
        request = validate(model, values, json_fields)
        if positional:
            return partial(action.action, request)
        return partial(action.action, **{parameter.name: request})

    publish_signature(parse, options)
    return parse


def positional_input(action: BoundAction, parameter: Parameter) -> bool:
    positional = parameter.kind == Parameter.POSITIONAL_ONLY
    if (
        positional
        and next(iter(native_signature(action.action).parameters))
        != parameter.name
    ):
        raise FastSproutError(
            f"CLI action {action.name} cannot expose a positional-only input after a dependency"
        )

    return positional
