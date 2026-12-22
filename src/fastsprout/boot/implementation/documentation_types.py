"""Find public service types from facade and group annotations."""

import sys
from collections.abc import Callable, Iterator
from dataclasses import fields
from inspect import get_annotations, getattr_static
from types import SimpleNamespace
from typing import get_args, get_type_hints

from fastsprout.actions.action import FunctionAction
from fastsprout.actions.service.datas.types import DataSConfiguration
from fastsprout.core.depends.stream.worker import STREAM_SOURCE
from fastsprout.interfaces.common.implementation.callable import (
    original_function,
)
from fastsprout.modular.implementation.namespace import has_declaration

__all__ = [
    "action_name",
    "annotations",
    "datas_options",
    "facade_actions",
    "generic_bases",
    "group_fields",
    "service_types",
]


def action_name(value: object) -> str | None:
    function = original_function(getattr_static(value, STREAM_SOURCE, value))
    if function is None:
        return None
    current: object = sys.modules.get(function.__module__)
    for part in function.__qualname__.split("."):
        current = getattr_static(current, part, None)
    if (
        original_function(getattr_static(current, STREAM_SOURCE, current))
        is function
    ):
        return f"{function.__module__}.{function.__qualname__}"
    return None


def facade_actions(facade: type[object]) -> Iterator[str]:
    members = {
        name: value
        for base in reversed(facade.__mro__)
        for name, value in vars(base).items()
    }
    for name, value in members.items():
        if (
            name.startswith("_")
            or isinstance(value, type)
            or not (isinstance(value, FunctionAction) or has_declaration(value))
        ):
            continue
        if path := action_name(value):
            yield path


def annotations(
    owner: type[object] | Callable[..., object],
) -> dict[str, object]:
    try:
        return get_annotations(owner, eval_str=True)
    except NameError:
        namespace = vars(sys.modules[owner.__module__])
        return {
            name: resolve_annotation(value, namespace)
            for name, value in get_annotations(owner).items()
        }


def resolve_annotation(value: object, namespace: dict[str, object]) -> object:
    if not isinstance(value, str):
        return value
    try:
        resolved: object = get_type_hints(
            SimpleNamespace(__annotations__={"value": value}),
            globalns=namespace,
            include_extras=True,
        )["value"]
        return resolved
    except (AttributeError, NameError, SyntaxError, TypeError):
        return value


def datas_options(group: type[object]) -> Iterator[object]:
    """Read service configuration without evaluating descriptors."""
    config = getattr_static(group, "config", None)
    if isinstance(config, DataSConfiguration):
        for field in fields(DataSConfiguration):
            yield getattr_static(config, field.name, None)


def generic_bases(group: type[object]) -> Iterator[object]:
    """Read declared generic arguments from a service and its bases."""
    for base in group.__mro__:
        originals: object = vars(base).get("__orig_bases__", ())
        if isinstance(originals, tuple):
            yield from originals


def group_fields(group: type[object]) -> Iterator[object]:
    for base in group.__mro__:
        yield from (
            value
            for name, value in annotations(base).items()
            if not name.startswith("_")
        )
        for name, member in vars(base).items():
            if (
                not name.startswith("_")
                and isinstance(member, property)
                and member.fget is not None
            ):
                yield annotations(member.fget).get("return")


def service_types(root: type[object]) -> set[type[object]]:
    """Follow public group fields without constructing a service."""
    pending = list(group_fields(root))
    services: set[type[object]] = set()
    while pending:
        candidate = pending.pop()
        pending.extend(get_args(candidate))
        if (
            isinstance(candidate, type)
            and candidate not in services
            and (
                getattr_static(candidate, "__action_group__", False)
                or getattr_static(candidate, "_is_protocol", False)
            )
        ):
            services.add(candidate)
            pending.extend(group_fields(candidate))
    return services
