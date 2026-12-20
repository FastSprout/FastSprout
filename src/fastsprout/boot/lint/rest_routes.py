"""Detect static conflicts with generated REST bulk routes."""

import astroid.nodes as nodes
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from fastsprout.actions.service.datas.schemas import SCHEMA_OPERATIONS
from fastsprout.interfaces.common.implementation.contract import group_name
from fastsprout.interfaces.rest.crud_routes import ROUTES

from .interface_decorators import (
    CRUD_BASE,
    configured_decorator,
    decorator_path,
    inherited_bases,
    inherits_datas,
    interface_name,
    rest_mode,
)

__all__ = ["register"]


def literal_operations(value: nodes.NodeNG) -> set[str] | None:
    if isinstance(value, nodes.Call):
        return literal_operation_call(value)
    if not isinstance(value, nodes.Set | nodes.Tuple | nodes.List):
        return None
    result: set[str] = set()
    for item in value.elts:
        if not isinstance(item, nodes.Const) or not isinstance(item.value, str):
            return None
        result.add(item.value)
    return result


def literal_operation_call(value: nodes.Call) -> set[str] | None:
    if value.func.as_string() in {"set", "frozenset"} and not value.keywords:
        if not value.args:
            return set()
        if len(value.args) == 1:
            return literal_operations(value.args[0])
    return None


def configured_operations(binding: object) -> set[str] | None:
    if not isinstance(binding, nodes.AssignName) or not isinstance(
        binding.parent, nodes.Assign | nodes.AnnAssign
    ):
        return None
    call = binding.parent.value
    if not isinstance(call, nodes.Call) or decorator_path(call)[0][-1:] != (
        "options",
    ):
        return None
    return call_operations(call)


def call_operations(call: nodes.Call) -> set[str] | None:
    operations: set[str] = {route.operation for route in ROUTES}
    for keyword in call.keywords:
        if keyword.arg == "operations":
            if (
                isinstance(keyword.value, nodes.Const)
                and keyword.value.value is None
            ):
                continue
            selected = literal_operations(keyword.value)
            if selected is None:
                return None
            operations = selected
    return operations - disabled_schemas(call)


def disabled_schemas(call: nodes.Call) -> set[str]:
    disabled: set[str] = set()
    for keyword in call.keywords:
        value = safe_infer(keyword.value)
        if keyword.arg in SCHEMA_OPERATIONS and (
            value is None
            or (isinstance(value, nodes.Const) and value.value is None)
        ):
            disabled.update(SCHEMA_OPERATIONS[keyword.arg])
    return disabled


def data_options(node: nodes.ClassDef) -> set[str] | None:
    """Return enabled operations when the configuration is statically known."""
    for cls in (node, *inherited_bases(node)):
        if cls.qname() == CRUD_BASE:
            break
        if bindings := cls.locals.get("config"):
            return configured_operations(bindings[-1])
    return {route.operation for route in ROUTES}


def service_methods(node: nodes.ClassDef) -> list[nodes.FunctionDef]:
    result: list[nodes.FunctionDef] = []
    seen: set[str] = set()
    for cls in (node, *inherited_bases(node)):
        if cls.qname() == CRUD_BASE:
            break
        result.extend(
            method for method in cls.mymethods() if method.name not in seen
        )
        seen.update(cls.locals)
    return result


def datas_declaration(decorators: list[nodes.NodeNG]) -> nodes.Call | None:
    for decorator in decorators:
        call = configured_decorator(decorator)
        if call is not None:
            path, reexport = decorator_path(call)
            if interface_name(path, reexport) == "rest" and path[-1:] == (
                "datas",
            ):
                return call
    return None


def rest_selection_value(decorator: nodes.NodeNG) -> nodes.NodeNG | None:
    call = configured_decorator(decorator)
    if call is None:
        return None
    path, reexport = decorator_path(call)
    if interface_name(path, reexport) != "rest" or path[-1:] == ("datas",):
        return None
    return next(
        (
            keyword.value
            for keyword in call.keywords
            if keyword.arg == "operations"
        ),
        None,
    )


def rest_selection(node: nodes.ClassDef) -> set[str] | None:
    for cls in (node, *inherited_bases(node)):
        if cls.decorators is None:
            continue
        for decorator in cls.decorators.nodes:
            if (value := rest_selection_value(decorator)) is not None:
                return literal_operations(value)
    return {route.operation for route in ROUTES}


def rest_options(node: nodes.ClassDef) -> set[str] | None:
    if node.decorators is None or not any(
        interface_name(*decorator_path(item)) == "rest"
        for item in node.decorators.nodes
    ):
        return None
    declaration = datas_declaration(node.decorators.nodes)
    if declaration is not None:
        operations = call_operations(declaration)
    elif inherits_datas(node):
        operations = data_options(node)
    else:
        return None
    selected = rest_selection(node)
    return (
        None
        if operations is None or selected is None
        else operations & selected
    )


def declared_routes(method: nodes.FunctionDef) -> list[tuple[str, str]]:
    if method.decorators is None:
        return []
    return [
        route
        for decorator in method.decorators.nodes
        if (route := route_binding(decorator)) is not None
    ]


def has_rest_binding(method: nodes.FunctionDef) -> bool:
    if method.decorators is None:
        return False
    return any(
        interface_name(path, reexport) == "rest" and rest_mode(path) is not None
        for decorator in method.decorators.nodes
        for path, reexport in (decorator_path(decorator),)
    )


def route_binding(decorator: nodes.NodeNG) -> tuple[str, str] | None:
    call = configured_decorator(decorator)
    if call is None:
        return None
    target = next(
        iter(call.args),
        next(
            (item.value for item in call.keywords if item.arg == "path"), None
        ),
    )
    if not isinstance(target, nodes.Const):
        return None
    path, reexport = decorator_path(call)
    mode = rest_mode(path) if interface_name(path, reexport) == "rest" else None
    if mode and isinstance(target.value, str):
        return mode, target.value
    return None


class ReservedBulkRouteChecker(BaseChecker):
    name = "fastsprout-reserved-bulk-route"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9528": (
                "REST route %r conflicts with generated %s",
                "reserved-bulk-route",
                "Use a different path or explicitly override the generated bulk operation.",
            )
        }

    def visit_classdef(self, node: nodes.ClassDef) -> None:
        operations = rest_options(node)
        if operations is None:
            return
        prefix = "/" + group_name(node.name).replace("_", "-")
        methods = service_methods(node)
        overrides = {
            method.name for method in methods if has_rest_binding(method)
        }
        for method in methods:
            self.check_method(method, prefix, operations - overrides)

    def check_method(
        self, method: nodes.FunctionDef, prefix: str, operations: set[str]
    ) -> None:
        for declared in declared_routes(method):
            for route in ROUTES:
                if (
                    route.suffix.startswith("/bulk")
                    and route.operation in operations
                    and declared
                    == (route.method.value.lower(), prefix + route.suffix)
                ):
                    self.add_message(
                        "reserved-bulk-route",
                        node=method,
                        args=(declared[1], route.operation),
                    )


def register(linter: PyLinter) -> None:
    linter.register_checker(ReservedBulkRouteChecker(linter))
