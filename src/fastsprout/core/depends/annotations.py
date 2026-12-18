"""Resolve class call annotations without evaluating unrelated fields."""

import ast
import inspect
import sys
import typing
from collections.abc import Callable, Collection, Container, Mapping
from functools import partial
from typing import cast, get_type_hints

from fastsprout.core.exceptions import FastSproutError

from .hint_shapes import (
    annotated_parts,
    missing_type_member,
    optional_hint,
    receiver_namespace,
    signature_owner,
    without_unavailable_supplied,
)
from .marker import DependsClass, dependency_marker
from .providers import partial_target

if sys.version_info >= (3, 14):
    # annotationlib is available starting with Python 3.14.
    # pylint: disable-next=local-import
    from annotationlib import Format  # pragma: no cover

__all__ = ["provider_hints", "provider_signature", "signature_hints"]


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
    supplied: Mapping[str, object],
    cache: dict[object, object] | None = None,
    *,
    forwarded: Collection[str] = (),
) -> dict[str, object]:
    if inspect.isclass(target):
        if cache is None:
            return class_hints(target, signature, supplied, forwarded)
        key = (
            provider_hints,
            id(function),
            id(target),
            frozenset(supplied),
            frozenset(forwarded),
        )
        if key not in cache:
            # Keep both objects alive so their ids cannot be reused in this invocation.
            cache[key] = (
                function,
                target,
                class_hints(target, signature, supplied, forwarded),
            )
        return cast(tuple[object, object, dict[str, object]], cache[key])[2]
    if not inspect.isroutine(target):
        target = type(target).__call__
    return signature_hints(function, target, signature, supplied)


def signature_hints(
    source: Callable[..., object],
    original: object,
    signature: inspect.Signature,
    supplied: Mapping[str, object] | None = None,
) -> dict[str, object]:
    localns = receiver_namespace(source, signature, supplied or {})
    explicit = signature_owner(source)
    if isinstance(original, partial):
        original = inspect.unwrap(partial_target(original))
    if getattr(explicit, "__signature__", None) is None:
        filtered = without_unavailable_supplied(
            original, supplied or {}, localns
        )
        if filtered is None:
            return get_type_hints(
                original, localns=localns, include_extras=True
            )
    else:
        filtered = {
            name: parameter.annotation
            for name, parameter in signature.parameters.items()
        } | {"return": signature.return_annotation}
        available = without_unavailable_supplied(
            original, supplied or {}, localns, annotations=filtered
        )
        filtered = available or filtered

    def annotations() -> None:
        """Hold the effective signature's annotations for type resolution."""

    annotations.__type_params__ = getattr(original, "__type_params__", ())
    annotations.__annotations__ = filtered
    return get_type_hints(
        annotations,
        globalns=getattr(original, "__globals__", {}),
        localns=localns,
        include_extras=True,
    )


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
    cls: type[object],
    signature: inspect.Signature,
    supplied: Container[str],
    forwarded: Container[str],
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
        cls, signature, globalns, dict(vars(owner)), supplied, forwarded
    )


def parameter_hints(
    cls: type[object],
    signature: inspect.Signature,
    globalns: dict[str, object],
    localns: dict[str, object],
    supplied: Container[str],
    forwarded: Container[str],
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

        def resolve(annotation: object, name: str = name) -> object:
            holder.__annotations__ = {name: annotation}
            return get_type_hints(
                holder, globalns=globalns, localns=localns, include_extras=True
            )[name]

        hints[name] = read_parameter_hint(
            cls,
            parameter,
            resolve,
            globalns | localns,
            supplied=name in supplied,
            forwarded=name in forwarded and name not in supplied,
        )
    return hints


type UnavailableHint = NameError | AttributeError


def read_parameter_hint(
    cls: type[object],
    parameter: inspect.Parameter,
    resolve: Callable[[object], object],
    namespace: dict[str, object],
    *,
    supplied: bool,
    forwarded: bool,
) -> object:
    annotation = parameter.annotation
    try:
        # Resolve the value type separately so metadata is evaluated once,
        # even when the value contains a forward reference.
        if not supplied and (parts := annotated_parts(annotation, namespace)):
            hint, error = resolve_annotated_hint(resolve, parts, namespace)
        else:
            hint, error = resolve_type_hint(annotation, resolve, namespace)
    except NameError as error:
        raise annotation_error(cls, error) from error
    if error is None or supplied:
        return hint
    try:
        return recover_parameter_hint(
            parameter, hint, namespace, error, forwarded
        )
    except (NameError, AttributeError) as unresolved:
        raise annotation_error(cls, unresolved) from unresolved


def annotation_error(
    cls: type[object], error: UnavailableHint
) -> FastSproutError:
    return FastSproutError(
        f"Cannot resolve dependency annotations for "
        f"{cls.__module__}.{cls.__qualname__}: {error}"
    )


def resolve_type_hint(
    annotation: object,
    resolve: Callable[[object], object],
    namespace: dict[str, object],
) -> tuple[object, UnavailableHint | None]:
    try:
        return resolve(annotation), None
    except NameError as error:
        return annotation, error
    except AttributeError as error:
        if not missing_type_member(annotation, namespace, error):
            raise
        return annotation, error


def recover_parameter_hint(
    parameter: inspect.Parameter,
    hint: object,
    namespace: dict[str, object],
    error: UnavailableHint,
    forwarded: bool,
) -> object:
    marker, _ = dependency_marker(parameter, hint)
    if isinstance(marker, DependsClass) and (
        marker.dependency is not None or forwarded
    ):
        return hint
    if marker is None and (
        forwarded
        or (parameter.default is None and optional_hint(hint, namespace))
    ):
        return hint
    raise error


def resolve_annotated_hint(
    resolve: Callable[[object], object],
    parts: tuple[ast.expr, list[ast.expr]],
    namespace: dict[str, object],
) -> tuple[object, UnavailableHint | None]:
    value, metadata = parts
    expression = ast.fix_missing_locations(
        ast.Expression(ast.Tuple(elts=metadata, ctx=ast.Load()))
    )
    annotation, error = resolve_type_hint(
        ast.unparse(value), resolve, namespace
    )
    items = eval(
        compile(expression, "<annotation metadata>", "eval"), namespace
    )
    value_type = object if error is not None else annotation
    return typing.Annotated[value_type, *items], error
