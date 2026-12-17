"""Check FastSprout interface declarations and service names."""

import astroid.nodes as nodes
from astroid.bases import Instance
from astroid.exceptions import AstroidError, TooManyLevelsError
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import (
    decorated_with_property,
    only_required_for_messages,
)
from pylint.lint import PyLinter

from fastsprout.interfaces.rest.options import DataSOptions
from fastsprout.interfaces.rest.rules import REST_MODES, valid_rest_stack

from .names import inferred_bases

__all__ = ["InterfaceOrderChecker", "register"]

ORDER = ("all_in", "rest", "web", "grpc", "cli", "mcp", "tui", "events")
RANK = {name: index for index, name in enumerate(ORDER)}
NAMESPACE = ("fastsprout", "interfaces")
SERVICE_BASE = "fastsprout.actions.service.simple_service.Service"
CRUD_BASE = "fastsprout.actions.service.datas.implementation.service.DataS"
ACTION_BASE = "fastsprout.actions.action.class_action.Action"
FACADE_BASE = "fastsprout.modular.implementation.facade.Facade"
DATAS_ATTRIBUTES = {
    *DataSOptions.__annotations__,
    "entity",
    "entity_type",
    "page_schema",
}
ROUTER_PATHS = {
    ("fastsprout", "interfaces", "rest", "APIRouter"),
    ("fastapi", "APIRouter"),
    ("fastapi", "routing", "APIRouter"),
}
ROUTER_METHODS = REST_MODES | {
    "add_api_route",
    "add_api_websocket_route",
    "add_route",
    "add_websocket_route",
    "api_route",
    "include_router",
    "route",
    "websocket_route",
}


def import_from_path(
    name: str, binding: nodes.ImportFrom
) -> tuple[tuple[str, ...], bool]:
    try:
        parent = binding.root().relative_to_absolute_name(
            binding.modname or "", binding.level
        )
    except TooManyLevelsError:
        return (), False
    module = tuple(parent.split("."))
    for original, alias in binding.names:
        if (alias or original) == name:
            return ((*module, original), module == NAMESPACE)
    return (), False


def import_path(name: str, binding: nodes.Import) -> tuple[str, ...]:
    for original, alias in binding.names:
        root = original.split(".", 1)[0]
        if (alias or root) == name:
            return tuple(original.split(".")) if alias else (root,)
    return ()


def assigned_path(
    binding: nodes.AssignName, seen: set[int]
) -> tuple[tuple[str, ...], bool]:
    if id(binding) in seen or not isinstance(
        binding.parent, nodes.Assign | nodes.AnnAssign
    ):
        return (), False
    seen.add(id(binding))
    value = binding.parent.value
    if isinstance(value, nodes.Name | nodes.Attribute):
        return decorator_path(value, seen)
    if isinstance(value, nodes.Call):
        path, reexport = decorator_path(value.func, seen)
        mode = rest_mode(path)
        path_argument = (
            mode != "query"
            and len(value.args) == 1
            and isinstance(value.args[0], nodes.Const)
            and isinstance(value.args[0].value, str | type(None))
        )
        if (
            path in ROUTER_PATHS
            or (mode is not None and path_argument)
            or (
                not value.args
                and (mode is not None or service_decorator(path, reexport))
            )
        ):
            return path, reexport
    return (), False


def imported_path(
    name: nodes.Name, seen: set[int]
) -> tuple[tuple[str, ...], bool]:
    _, bindings = name.lookup(name.name)
    if len(bindings) != 1:
        return (), False
    binding = bindings[0]
    if isinstance(binding, nodes.ImportFrom):
        return import_from_path(name.name, binding)
    if isinstance(binding, nodes.Import):
        return import_path(name.name, binding), False
    if isinstance(binding, nodes.AssignName):
        return assigned_path(binding, seen)
    return (), False


def decorator_path(
    decorator: nodes.NodeNG,
    seen: set[int] | None = None,
) -> tuple[tuple[str, ...], bool]:
    target = decorator.func if isinstance(decorator, nodes.Call) else decorator
    attributes: list[str] = []
    while isinstance(target, nodes.Attribute):
        attributes.append(target.attrname)
        target = target.expr
    if not isinstance(target, nodes.Name):
        return (), False
    imported, reexport = imported_path(target, set() if seen is None else seen)
    return (*imported, *reversed(attributes)), reexport or imported == NAMESPACE


def interface_name(path: tuple[str, ...], reexport: bool) -> str | None:
    if path[:2] != NAMESPACE:
        return None
    tail = path[2:]
    if tail[:2] == ("common", "all_in"):
        return "all_in"
    if not tail or tail[0] not in RANK:
        return None
    if reexport or len(tail) == 1 or tail[0] == tail[1]:
        return tail[0]
    return None


def rest_mode(path: tuple[str, ...]) -> str | None:
    tail = path[2:]
    if tail[:2] == ("rest", "rest"):
        tail = tail[1:]
    if len(tail) == 2 and tail[1] in REST_MODES:
        return tail[1]
    return None


def service_decorator(path: tuple[str, ...], reexport: bool) -> bool:
    return interface_name(path, reexport) is not None or (
        path[:2] == ("fastsprout", "actions") and path[-1] == "action"
    )


def service_decorated(node: nodes.ClassDef | nodes.FunctionDef) -> bool:
    return node.decorators is not None and any(
        service_decorator(*decorator_path(decorator))
        for decorator in node.decorators.nodes
    )


def inherits_datas(node: nodes.ClassDef) -> bool:
    pending = inferred_bases(node)
    seen: set[nodes.ClassDef] = set()
    while pending:
        base = pending.pop()
        if base.qname() == CRUD_BASE:
            return True
        seen.add(base)
        pending.update(inferred_bases(base) - seen)
    return False


def is_native_router(node: nodes.NodeNG) -> bool:
    path, _ = decorator_path(node)
    if path in ROUTER_PATHS:
        return True
    inferred = safe_infer(node)
    return (
        isinstance(inferred, nodes.ClassDef | Instance)
        and inferred.qname() == "fastapi.routing.APIRouter"
    )


class InterfaceOrderChecker(BaseChecker):
    name = "fastsprout-interface-order"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.services: set[nodes.ClassDef] = set()
        self.msgs = {
            "E9527": (
                "APIRouter belongs on the application; use @rest on methods in %r",
                "api-router-in-service",
                "Do not construct or register native routers inside a FastSprout service. Custom APIRouter instances belong at the application level.",
            ),
            "C9526": (
                "Declare the entity and DataS settings for %r in the REST decorator",
                "rest-datas-declaration",
                "Use @rest.datas(Entity, ...) on a class without a DataS base or class-level DataS settings.",
            ),
            "E9515": (
                "Decorate public method %r with @action or an interface decorator",
                "missing-action-decorator",
                "Type checkers need the decorator on the method to check its signature.",
            ),
            "C9514": (
                "Service class %r must have a name ending in Service",
                "service-class-name",
                "Use the Service suffix on action groups and service subclasses.",
            ),
            "C9513": (
                "Incompatible REST decorators on one action: %s",
                "incompatible-rest-decorators",
                "Only GET with query and PATCH with PUT can be combined.",
            ),
            "C9512": (
                "Interface decorators must follow this order: %s",
                "interface-decorator-order",
                "Keep FastSprout interface decorators in canonical order from top to bottom.",
            ),
        }

    def open(self) -> None:
        self.services.clear()

    def check_order(self, node: nodes.ClassDef | nodes.FunctionDef) -> None:
        if node.decorators is None:
            return
        names = []
        modes = []
        for decorator in node.decorators.nodes:
            path, reexport = decorator_path(decorator)
            if (name := interface_name(path, reexport)) is not None:
                names.append(name)
                if name == "rest" and (mode := rest_mode(path)) is not None:
                    modes.append(mode)
        self.check_rest(node, modes)
        self.report_order(node, names, node.decorators.fromlineno)

    def check_rest(
        self, node: nodes.ClassDef | nodes.FunctionDef, modes: list[str]
    ) -> None:
        if not valid_rest_stack(modes):
            self.add_message(
                "incompatible-rest-decorators",
                node=node,
                args=(", ".join(f"@rest.{mode}" for mode in modes),),
            )

    def report_order(
        self,
        node: nodes.ClassDef | nodes.FunctionDef,
        names: list[str],
        line: int,
    ) -> None:
        expected = sorted(names, key=RANK.__getitem__)
        if names != expected:
            self.add_message(
                "interface-decorator-order",
                node=node,
                line=line,
                args=(", ".join(f"@{name}" for name in expected),),
            )

    def visit_classdef(self, node: nodes.ClassDef) -> None:
        self.check_order(node)
        self.check_datas_declaration(node)
        if node.qname() not in {SERVICE_BASE, CRUD_BASE} and self.is_service(
            node
        ):
            self.services.add(node)
            if not node.name.endswith("Service"):
                self.add_message(
                    "service-class-name", node=node, args=(node.name,)
                )
            self.check_methods(node)

    def check_datas_declaration(self, node: nodes.ClassDef) -> None:
        if node.decorators is None:
            return
        for decorator in node.decorators.nodes:
            path, reexport = decorator_path(decorator)
            if interface_name(path, reexport) != "rest" or path[-1] != "datas":
                continue
            if (
                not isinstance(decorator, nodes.Call)
                or len(decorator.args) != 1
                or isinstance(decorator.args[0], nodes.Starred)
                or any(option.arg == "entity" for option in decorator.keywords)
                or DATAS_ATTRIBUTES.intersection(node.locals)
                or inherits_datas(node)
            ):
                self.add_message(
                    "rest-datas-declaration", node=node, args=(node.name,)
                )

    def check_methods(self, node: nodes.ClassDef) -> None:
        for method in node.mymethods():
            if (
                not method.name.startswith("_")
                and not decorated_with_property(method)
                and not service_decorated(method)
            ):
                self.add_message(
                    "missing-action-decorator",
                    node=method,
                    line=method.fromlineno,
                    args=(method.name,),
                )

    def check_native_router(
        self, node: nodes.NodeNG, router: nodes.NodeNG
    ) -> None:
        owner = next(
            (
                parent
                for parent in node.node_ancestors()
                if isinstance(parent, nodes.ClassDef)
            ),
            None,
        )
        if owner in self.services and is_native_router(router):
            self.add_message(
                "api-router-in-service", node=node, args=(owner.name,)
            )

    @only_required_for_messages("api-router-in-service")
    def visit_call(self, node: nodes.Call) -> None:
        if isinstance(node.func, nodes.Name | nodes.Attribute):
            self.check_native_router(node, node.func)

    @only_required_for_messages("api-router-in-service")
    def visit_attribute(self, node: nodes.Attribute) -> None:
        if node.attrname in ROUTER_METHODS:
            self.check_native_router(node, node.expr)

    @only_required_for_messages("api-router-in-service")
    def visit_assign(self, node: nodes.Assign | nodes.AnnAssign) -> None:
        if isinstance(node.value, nodes.Name | nodes.Attribute):
            self.check_native_router(node, node.value)

    @only_required_for_messages("api-router-in-service")
    def visit_annassign(self, node: nodes.AnnAssign) -> None:
        router = node.annotation if node.value is None else node.value
        if isinstance(router, nodes.Name | nodes.Attribute):
            self.check_native_router(node, router)

    @staticmethod
    def is_service(node: nodes.ClassDef) -> bool:
        try:
            ancestors = tuple(node.ancestors())
        except AstroidError:
            ancestors = ()
        bases = {ancestor.qname() for ancestor in ancestors}
        bases.update(
            inferred.qname()
            for cls in (node, *ancestors)
            for base in cls.bases
            if isinstance(base, nodes.Subscript)
            and isinstance(inferred := safe_infer(base.value), nodes.ClassDef)
        )
        return not bases.intersection({ACTION_BASE, FACADE_BASE}) and (
            SERVICE_BASE in bases
            or CRUD_BASE in bases
            or any(service_decorated(cls) for cls in (node, *ancestors))
        )

    visit_functiondef = check_order
    visit_asyncfunctiondef = check_order


def register(linter: PyLinter) -> None:
    linter.register_checker(InterfaceOrderChecker(linter))
