"""Resolve effective callable signature annotations."""

import inspect
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from functools import partial
from threading import Lock
from types import FunctionType
from typing import cast, get_type_hints

from .hint_shapes import (
    receiver_namespace,
    signature_owner,
    simple_annotation_name,
    without_unavailable_supplied,
)
from .providers import partial_target

__all__ = [
    "LazySignature",
    "closure_namespace",
    "first_parameter",
    "resolve_signature_in_order",
    "signature_hints",
]


def closure_namespace(function: object) -> dict[str, object]:
    if inspect.ismethod(function):
        function = function.__func__
    if not inspect.isfunction(function) or function.__closure__ is None:
        return {}
    try:
        return {
            name: cell.cell_contents
            for name, cell in zip(
                function.__code__.co_freevars, function.__closure__, strict=True
            )
        }
    except ValueError:
        return {}


class LazySignature:
    def __init__(self, function: Callable[..., object]) -> None:
        self.function = function
        self.lock: AbstractContextManager[object] = Lock()
        self.value: inspect.Signature | None = None

    def __call__(self) -> inspect.Signature:
        with self.lock:
            if self.value is None:
                self.value = inspect.signature(self.function)
            return self.value


def first_parameter(function: Callable[..., object]) -> str | None:
    if (
        isinstance(function, FunctionType)
        and not {"__signature__", "__text_signature__", "__wrapped__"}
        & vars(function).keys()
    ):
        code = function.__code__
        if code.co_argcount:
            return code.co_varnames[0]
        return None
    return next(iter(inspect.signature(function).parameters), None)


def signature_hints(
    source: Callable[..., object],
    original: object,
    signature: inspect.Signature,
    supplied: Mapping[str, object] | None = None,
) -> dict[str, object]:
    explicit = signature_owner(source)
    if isinstance(original, partial):
        original = inspect.unwrap(partial_target(original))
    localns = closure_namespace(original)
    localns.update(receiver_namespace(source, signature, supplied or {}))
    if getattr(explicit, "__signature__", None) is None:
        filtered = without_unavailable_supplied(
            original, supplied or {}, localns
        )
        if filtered is None:
            return get_type_hints(
                original, localns=localns, include_extras=True
            )
        declared = dict(
            cast(Mapping[str, object], getattr(original, "__annotations__", {}))
        )
    else:
        declared = {
            name: parameter.annotation
            for name, parameter in signature.parameters.items()
        } | {"return": signature.return_annotation}
        filtered = without_unavailable_supplied(
            original, supplied or {}, localns, annotations=declared
        )
        filtered = filtered if filtered is not None else declared

    return resolve_signature_hints(
        original,
        declared,
        supplied or {},
        localns,
        declared.keys() - filtered.keys(),
    )


def resolve_signature_hints(
    original: object,
    declared: Mapping[str, object],
    supplied: Mapping[str, object],
    localns: dict[str, object],
    missing: set[str],
) -> dict[str, object]:

    def annotations() -> None:
        """Hold the effective signature's annotations for type resolution."""

    annotations.__type_params__ = getattr(original, "__type_params__", ())
    globalns = getattr(original, "__globals__", {})
    if not missing:
        annotations.__annotations__ = dict(declared)
        return get_type_hints(
            annotations, globalns=globalns, localns=localns, include_extras=True
        )
    return resolve_signature_in_order(
        original, annotations, declared, supplied, localns
    )


def resolve_signature_in_order(
    original: object,
    annotations: Callable[[], None],
    declared: Mapping[str, object],
    supplied: Mapping[str, object],
    localns: Mapping[str, object],
) -> dict[str, object]:
    globalns = getattr(original, "__globals__", {})
    result: dict[str, object] = {}
    for name, annotation in declared.items():
        annotations.__annotations__ = {name: annotation}
        try:
            result.update(
                get_type_hints(
                    annotations,
                    globalns=globalns,
                    localns=localns,
                    include_extras=True,
                )
            )
        except NameError as error:
            if (
                name not in supplied
                or error.name != simple_annotation_name(annotation)
                or without_unavailable_supplied(
                    original, supplied, localns, annotations={name: annotation}
                )
                is None
            ):
                raise
    return result
