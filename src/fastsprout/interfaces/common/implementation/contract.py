"""Read the public signature of a native action without its injection inputs."""

import collections.abc as abc
import inspect
from functools import partial
from typing import NamedTuple, get_args, get_origin

from pydantic.alias_generators import to_snake

from fastsprout.actions.action import Action
from fastsprout.core.depends.annotations import signature_hints
from fastsprout.core.depends.marker import dependency_marker
from fastsprout.core.depends.providers import partial_target
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.aliases import resolve_alias, resolve_type_parameters

from ..declaration import BoundAction, Operation, OperationBinding
from .callable import original_function
from .metadata import packaged_documentation

__all__ = [
    "ActionContract",
    "action_contract",
    "group_name",
    "publish_signature",
    "stream_item_type",
]


class ActionContract(NamedTuple):
    name: str
    description: str | None
    signature: inspect.Signature
    hierarchy: tuple[str, ...]
    operation: Operation
    key: inspect.Parameter | None
    stream_item: object = None


def publish_signature(
    endpoint: abc.Callable[..., object], signature: inspect.Signature
) -> None:
    annotations = {
        parameter.name: parameter.annotation
        for parameter in signature.parameters.values()
        if parameter.annotation is not inspect.Parameter.empty
    }
    if signature.return_annotation is not inspect.Signature.empty:
        annotations["return"] = signature.return_annotation
    vars(endpoint)["__signature__"] = signature
    endpoint.__annotations__ = annotations


def stream_item_type(source: object, result: object) -> object:
    """Return None for a single result and Signature.empty for an untyped stream."""
    result, generics, _ = resolve_alias(result)
    origin = get_origin(result) or result
    if origin in (
        abc.AsyncGenerator,
        abc.AsyncIterable,
        abc.AsyncIterator,
        abc.Generator,
        abc.Iterator,
    ):
        items = get_args(result)
    elif (
        inspect.isasyncgenfunction(source)
        or inspect.isgeneratorfunction(source)
        or inspect.isgeneratorfunction(original_function(source))
        or inspect.isasyncgenfunction(original_function(source))
    ):
        items = get_args(result) if origin is abc.Iterable else ()
    else:
        return None
    item = (items or (inspect.Signature.empty,))[0]
    item = resolve_type_parameters(item, generics)
    return type(None) if item is None else item


def action_description(
    original: object, metadata_kind: str | None
) -> str | None:
    if type(original) is partial and "__doc__" not in vars(original):
        original = original_function(original)
        if original is None:
            return None
    description = original.__doc__
    if description is not None or metadata_kind is None:
        return description
    function = original_function(original)
    if function is None:
        return None
    packaged = packaged_documentation(
        function, metadata_kind, section="descriptions"
    )
    return packaged if isinstance(packaged, str) else None


def inspect_action(
    action: BoundAction, source: abc.Callable[..., object]
) -> tuple[object, inspect.Signature, dict[str, object]]:
    try:
        original = inspect.unwrap(source)
        target = (
            inspect.unwrap(partial_target(original))
            if isinstance(original, partial)
            else original
        )
        if not inspect.isroutine(target) and not inspect.isclass(target):
            target = inspect.unwrap(target.__call__)
            if not isinstance(original, partial):
                original = target
        native = inspect.signature(source)
        return original, native, signature_hints(source, target, native)
    except FastSproutError:
        raise
    except (
        AttributeError,
        NameError,
        SyntaxError,
        TypeError,
        ValueError,
    ) as error:
        raise FastSproutError(
            f"Cannot inspect action {action.name}: {error}"
        ) from error


def group_name(name: str) -> str:
    name = to_snake(name)
    return name.removesuffix("_service") or name


def action_contract(
    action: BoundAction,
    *,
    expose: abc.Callable[[object], bool] | None = None,
    prepare: abc.Callable[[inspect.Parameter], inspect.Parameter] = lambda p: p,
    metadata_kind: str | None = None,
) -> ActionContract:
    native_action = action.action
    source = (
        native_action.__call__
        if isinstance(native_action, Action)
        else native_action
    )
    original, native, hints = inspect_action(action, source)
    result = hints.get("return", native.return_annotation)
    parameters = []
    inputs = []
    for parameter in native.parameters.values():
        annotation = hints.get(parameter.name, parameter.annotation)
        parameter = prepare(parameter.replace(annotation=annotation))
        marker, _ = dependency_marker(parameter, parameter.annotation)
        if marker is None or (expose is not None and expose(marker)):
            parameters.append(parameter)
        if marker is None:
            inputs.append(parameter)
    groups = tuple(group_name(group.name) for group in action.groups)
    name = to_snake(action.name)
    keep_name = len(groups) != 1 or action.groups[-1].members > 1
    hierarchy = (*groups, name) if keep_name else groups
    operation = next(
        (
            item.value
            for item in (*action.bindings, *action.group_bindings)
            if isinstance(item, OperationBinding)
        ),
        Operation.COMMAND,
    )
    return ActionContract(
        name,
        action_description(original, metadata_kind),
        native.replace(parameters=parameters, return_annotation=result),
        tuple(segment.replace("_", "-") for segment in hierarchy),
        operation,
        inputs[0] if inputs and len(groups) < 2 else None,
        stream_item_type(original, result),
    )
