"""Resolve effective callable signature annotations."""

import ast
import copy
import dis
import inspect
import typing
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager
from functools import partial
from threading import Lock
from types import CodeType, FunctionType
from typing import cast, get_args, get_origin, get_type_hints

from .hint_shapes import (
    receiver_namespace,
    signature_owner,
    simple_annotation_name,
    type_arguments,
    without_unavailable_supplied,
)
from .providers import partial_target

__all__ = [
    "LazySignature",
    "first_parameter",
    "missing_condition_name",
    "missing_type_name",
    "resolve_signature_in_order",
    "signature_hints",
    "type_names",
]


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
        if not (
            code.co_kwonlyargcount
            or code.co_flags & (inspect.CO_VARARGS | inspect.CO_VARKEYWORDS)
        ):
            return None
    return next(iter(inspect.signature(function).parameters), None)


def annotation_expressions(annotation: str) -> Iterator[ast.Expression]:
    expressions = [ast.parse(annotation, mode="eval")]
    for candidate in expressions:
        yield candidate
        for node in ast.walk(candidate):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                try:
                    expressions.append(ast.parse(node.value, mode="eval"))
                except SyntaxError:
                    continue


def mark_conditions(
    expression: ast.Expression, name: str, marker: str
) -> ast.Expression:
    marked = copy.deepcopy(expression)
    for node in ast.walk(marked):
        if isinstance(node, ast.IfExp):
            for value in ast.walk(node.test):
                if isinstance(value, ast.Name) and value.id == name:
                    value.id = marker
    return marked


def condition_instruction(
    expression: ast.Expression, name: str, code: CodeType, offset: int
) -> bool:
    marker = "__fastsprout_condition__"
    while marker in code.co_names:
        marker += "_"
    marked = mark_conditions(expression, name, marker)
    original = [
        instruction
        for instruction in dis.get_instructions(code)
        if instruction.opname != "EXTENDED_ARG"
    ]
    changed = [
        instruction
        for instruction in dis.get_instructions(
            compile(marked, "<string>", "eval")
        )
        if instruction.opname != "EXTENDED_ARG"
    ]
    return any(
        instruction.offset == offset and changed[index].argval == marker
        for index, instruction in enumerate(original)
    )


def missing_condition_name(
    annotation: str | typing.ForwardRef, error: NameError
) -> bool:
    if isinstance(annotation, typing.ForwardRef):
        annotation = annotation.__forward_arg__
    trace = error.__traceback__
    evaluated = None
    while trace is not None:
        if trace.tb_frame.f_code.co_filename == "<string>":
            evaluated = trace
        trace = trace.tb_next
    assert evaluated is not None
    return any(
        condition_instruction(
            candidate,
            error.name or "",
            evaluated.tb_frame.f_code,
            evaluated.tb_lasti,
        )
        for candidate in annotation_expressions(annotation)
        if compile(candidate, "<string>", "eval") == evaluated.tb_frame.f_code
    )


def missing_type_name(
    annotation: object, namespace: dict[str, object], name: str
) -> bool:
    return name in type_names(annotation, namespace)


def type_names(annotation: object, namespace: dict[str, object]) -> set[str]:
    if isinstance(annotation, typing.ForwardRef):
        if annotation.__forward_module__ is not None:
            return set()
        annotation = annotation.__forward_arg__
    if isinstance(annotation, str):
        expression = ast.parse(annotation, mode="eval").body
        return expression_type_names(expression, namespace)
    origin = get_origin(annotation)
    if origin is typing.Literal:
        return set()
    args = get_args(annotation)
    return set().union(
        *(
            type_names(part, namespace)
            for part in (args[:1] if origin is typing.Annotated else args)
        )
    )


def expression_type_names(
    expression: ast.expr, namespace: dict[str, object]
) -> set[str]:
    match expression:
        case ast.Name(id=identifier):
            return {identifier}
        case ast.Constant(value=str(source)):
            return type_names(source, namespace)
        case (
            ast.Attribute(value=owner)
            | ast.Subscript(value=owner)
            | ast.Starred(value=owner)
        ):
            names = expression_type_names(owner, namespace)
        case ast.List(elts=items) | ast.Tuple(elts=items):
            return set().union(
                *(expression_type_names(item, namespace) for item in items)
            )
        case _:
            names = set()
    return names.union(
        *(
            expression_type_names(part, namespace)
            for part in type_arguments(expression, namespace)
        )
    )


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
    localns: dict[str, type],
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
    annotations: FunctionType,
    declared: Mapping[str, object],
    supplied: Mapping[str, object],
    localns: Mapping[str, object],
    *,
    unresolved: Callable[[object, NameError], bool] | None = None,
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
            if unresolved is not None and unresolved(annotation, error):
                continue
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
