"""Resolve class call annotations without evaluating unrelated fields."""

import inspect
import sys
from collections.abc import Callable, Collection, Container
from typing import Any, get_type_hints

from fastsprout.core.exceptions import FastSproutError

from .marker import DependsClass

if sys.version_info >= (3, 14):
    from annotationlib import Format  # pragma: no cover

__all__ = ["provider_hints", "provider_signature"]


def provider_signature(
    function: Callable[..., object], target: object
) -> inspect.Signature:
    if sys.version_info >= (3, 14):  # pragma: no cover
        if inspect.isclass(target):
            return inspect.signature(
                function, annotation_format=Format.FORWARDREF
            )
    return inspect.signature(function)


def provider_hints(
    function: Callable[..., object],
    target: object,
    signature: inspect.Signature,
    supplied: Collection[str],
    cache: dict[object, Any] | None = None,
) -> dict[str, object]:
    if inspect.isclass(target):
        if cache is None:
            return class_hints(target, signature, supplied)
        key = (provider_hints, id(function), id(target), frozenset(supplied))
        if key not in cache:
            # Keep both objects alive so their ids cannot be reused in this invocation.
            cache[key] = (
                function,
                target,
                class_hints(target, signature, supplied),
            )
        return cache[key][2]
    if not inspect.isroutine(target):
        target = type(target).__call__
    return get_type_hints(target, include_extras=True)


def constructor_source(
    cls: type[object], signature: inspect.Signature
) -> tuple[Callable[..., object], type[object]]:
    metaclass = type(cls)
    owner = next(base for base in metaclass.__mro__ if "__call__" in vars(base))
    candidates = [
        (metaclass.__call__, owner),
        *(
            (getattr(cls, name), base)
            for base in cls.__mro__
            for name in ("__new__", "__init__")
            if name in vars(base)
        ),
    ]
    for candidate, owner in candidates:
        try:
            params = tuple(
                provider_signature(candidate, cls).parameters.values()
            )[1:]
        except (TypeError, ValueError):
            continue
        if params == tuple(signature.parameters.values()):
            return inspect.unwrap(candidate), owner
    return cls, cls


def class_hints(
    cls: type[object], signature: inspect.Signature, supplied: Container[str]
) -> dict[str, object]:
    annotations = {
        name: parameter.annotation
        for name, parameter in signature.parameters.items()
        if parameter.annotation is not inspect.Parameter.empty
    }

    if not annotations:
        return {}

    source, owner = constructor_source(cls, signature)
    globalns = getattr(source, "__globals__", None)
    if globalns is None:
        globalns = {
            name: value
            for base in reversed(cls.__mro__)
            if (module := inspect.getmodule(base)) is not None
            for name, value in vars(module).items()
        }
    return parameter_hints(
        cls, signature, globalns, dict(vars(owner)), supplied
    )


def parameter_hints(
    cls: type[object],
    signature: inspect.Signature,
    globalns: dict[str, object],
    localns: dict[str, object],
    supplied: Container[str],
) -> dict[str, object]:
    def holder() -> None:
        """Hold constructor parameter annotations for resolution."""

    hints: dict[str, object] = {}
    parameters = (
        (name, parameter)
        for name, parameter in signature.parameters.items()
        if parameter.annotation is not inspect.Parameter.empty
    )
    for name, parameter in parameters:
        holder.__annotations__ = {name: parameter.annotation}
        try:
            hints.update(
                get_type_hints(
                    holder,
                    globalns=globalns,
                    localns=localns,
                    include_extras=True,
                )
            )
        except NameError as error:
            default = parameter.default
            if name in supplied or (
                isinstance(default, DependsClass)
                and default.dependency is not None
            ):
                continue
            raise FastSproutError(
                f"Cannot resolve dependency annotations for "
                f"{cls.__module__}.{cls.__qualname__}: {error}"
            ) from error
    return hints
