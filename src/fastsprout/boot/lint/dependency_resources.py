"""Find statically identifiable yielding dependency chains."""

import astroid.nodes as nodes
from astroid.util import safe_infer

from .interface_decorators import (
    configured_decorator,
    decorator_path,
    service_decorator,
)
from .stream_types import annotation_layers
from .sync_dependency_calls import (
    dependency_provider,
    is_dependency_marker,
    provider_function,
)

__all__ = [
    "known_decorators",
    "known_generator",
    "parameter_yields",
    "yielding_dependency",
]


def known_decorators(target: nodes.FunctionDef, *, action: bool) -> bool:
    return target.decorators is None or all(
        (
            isinstance(decorator := safe_infer(item), nodes.ClassDef)
            and decorator.qname()
            in {"builtins.staticmethod", "builtins.classmethod"}
        )
        or (action and service_decorator(*decorator_path(item)))
        for item in target.decorators.nodes
    )


def known_generator(target: nodes.FunctionDef, *, action: bool) -> bool:
    return target.is_generator() and known_decorators(target, action=action)


def yielding_dependency(
    value: nodes.NodeNG | None, seen: frozenset[int] = frozenset()
) -> bool:
    value = configured_decorator(value) if value is not None else None
    if value is None or not is_dependency_marker(value.func):
        return False
    provider = dependency_provider(value)
    target = None if provider is None else provider_function(provider)
    if (
        target is None
        or id(target) in seen
        or not known_decorators(target, action=False)
    ):
        return False
    if target.is_generator():
        return True
    return provider_yields(target, seen | {id(target)})


def provider_yields(target: nodes.FunctionDef, seen: frozenset[int]) -> bool:
    arguments = [*(target.args.posonlyargs or ()), *(target.args.args or ())]
    annotations = [
        *(target.args.posonlyargs_annotations or ()),
        *(target.args.annotations or ()),
    ]
    defaults = target.args.defaults or ()
    offset = len(arguments) - len(defaults)
    return any(
        parameter_yields(default, annotation, seen)
        for default, annotation in zip(
            [*([None] * offset), *defaults], annotations, strict=True
        )
    ) or any(
        parameter_yields(default, annotation, seen)
        for default, annotation in zip(
            target.args.kw_defaults or (),
            target.args.kwonlyargs_annotations or (),
            strict=True,
        )
    )


def parameter_yields(
    default: nodes.NodeNG | None,
    annotation: nodes.NodeNG | None,
    seen: frozenset[int] = frozenset(),
) -> bool:
    if default is not None and not isinstance(default, nodes.Const):
        return yielding_dependency(default, seen)
    for metadata in annotation_layers(annotation):
        for value in reversed(metadata.elts[1:]):
            if not isinstance(value, nodes.Const):
                return isinstance(value, nodes.NodeNG) and yielding_dependency(
                    value, seen
                )
    return False
