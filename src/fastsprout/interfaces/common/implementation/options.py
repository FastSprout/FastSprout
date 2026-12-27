"""Expose Pydantic request fields as Typer options."""

from collections.abc import Callable
from functools import partial
from inspect import Parameter, Signature

import typer
from pydantic import BaseModel, ValidationError
from pydantic.fields import FieldInfo
from typer.main import get_command

from fastsprout.core import FastSproutError

from ..declaration import BoundAction
from ..terminal import CLIUsageError
from .contract import publish_signature
from .terminal import (
    decode,
    needs_json,
    option_type,
    positional_input,
    request_model,
)

__all__ = ["callback", "parse_options"]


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


def supplied(
    values: dict[str, object], json_fields: set[str]
) -> dict[str, object]:
    return {
        name: decode(value)
        if name in json_fields and isinstance(value, str)
        else value
        for name, value in values.items()
        if value is not None
    }


def validate(
    model: type[BaseModel], values: dict[str, object], json_fields: set[str]
) -> BaseModel:
    try:
        return model.model_validate(supplied(values, json_fields), by_name=True)
    except ValidationError as error:
        messages = [
            f"--{'/'.join(map(str, issue['loc'])).replace('_', '-')}: {issue['msg']}"
            for issue in error.errors(include_input=False, include_url=False)
        ]
        raise CLIUsageError("\n".join(messages)) from error


def callback(
    action: BoundAction, signature: Signature
) -> Callable[..., object]:
    model = request_model(action, signature)
    if model is None:
        return lambda: action.action
    parameter = next(iter(signature.parameters.values()))
    positional = positional_input(action, parameter)
    options, json_fields = request_options(model)

    def parse(**values: object) -> Callable[[], object]:
        request = validate(model, values, json_fields)
        if positional:
            return partial(action.action, request)
        return partial(action.action, **{parameter.name: request})

    publish_signature(parse, options)
    return parse


def parse_options(model: type[BaseModel], args: list[str]) -> dict[str, object]:
    """Parse supplied flags with the CLI types, leaving missing fields to the form."""
    signature, structured = request_options(model)

    def collect(**values: object) -> dict[str, object]:
        return supplied(values, structured)

    publish_signature(collect, signature)
    app = typer.Typer(add_completion=False)
    app.command(add_help_option=False)(collect)
    command = get_command(app)
    for param in command.params:
        param.required = False
    try:
        with command.make_context(model.__name__, args) as ctx:
            return command.invoke(ctx)
    except typer.TyperException as error:
        raise CLIUsageError(error.format_message()) from error
