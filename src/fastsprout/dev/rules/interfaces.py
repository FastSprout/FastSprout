"""Check FastSprout interface declarations and service names."""

import astroid.nodes as nodes
from astroid.bases import Instance
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import only_required_for_messages
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from fastsprout.interfaces.rest.rules import REST_MODES, valid_rest_stack

from .dataclass_checks import action_dataclass
from .group_factory import GroupFactoryChecker
from .interface_decorators import (
    CRUD_BASE,
    RANK,
    ROUTER_PATHS,
    SERVICE_BASE,
    configured_decorator,
    decorator_path,
    inherited_bases,
    interface_name,
    is_service,
    missing_action_return,
    needs_action,
    rest_mode,
)
from .rest_selection import group_targets
from .returned_stream import ReturnedStreamChecker
from .sync_dependency_calls import SyncDependencyCallChecker

__all__ = ["InterfaceOrderChecker", "register"]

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
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9541": (
                "Actions and services cannot be dataclasses",
                "dataclass-action",
                "Use a separate dataclass for input or output instead of making an action or service a dataclass.",
            ),
            "E9527": (
                "APIRouter belongs on the application; use @rest on methods in %r",
                "api-router-in-service",
                "Do not construct or register native routers inside a FastSprout service. Custom APIRouter instances belong at the application level.",
            ),
            "C9526": (
                "Use .datas(operations=...) once per interface on %r",
                "rest-datas-declaration",
                "Inherit DataS[Entity] and set service options with DataS.options(...).",
            ),
            "E9515": (
                "Decorate public method %r with @action or an interface decorator",
                "missing-action-decorator",
                "Type checkers need the decorator on the method to check its signature.",
            ),
            "E9516": (
                "Annotate the result of action %r",
                "missing-action-result",
                "Actions need a result annotation for interface schema generation.",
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
        if (decorator := action_dataclass(node)) is not None:
            self.add_message("dataclass-action", node=decorator)
        if node.decorators is not None:
            self.check_datas_declaration(node, node.decorators.nodes)
        if node.qname() not in {SERVICE_BASE, CRUD_BASE} and self.is_service(
            node
        ):
            self.services.add(node)
            if not node.name.endswith("Service"):
                self.add_message(
                    "service-class-name", node=node, args=(node.name,)
                )
            self.check_methods(node)

    def check_datas_declaration(
        self, node: nodes.ClassDef, decorators: list[nodes.NodeNG]
    ) -> None:
        seen: set[str] = set()
        grouped: set[str] = set()
        for decorator in decorators:
            call = configured_decorator(decorator)
            path, reexport = decorator_path(
                call if call is not None else decorator
            )
            name = interface_name(path, reexport)
            keys = {item.arg for item in call.keywords} if call else set()
            if path[-1:] == ("datas",) and name == "all_in" and call:
                targets = group_targets(call)
                invalid = keys - {"exclude"} != {"operations"} or (
                    targets is not None
                    and (not targets or bool(grouped & targets))
                )
                grouped.update(targets or ())
            elif name and path[-1] == "datas":
                invalid = (
                    name in seen
                    or call is None
                    or bool(call.args)
                    or keys != {"operations"}
                )
                seen.add(name)
            else:
                invalid = name is not None and "operations" in keys
            if invalid:
                self.add_message(
                    "rest-datas-declaration", node=node, args=(node.name,)
                )
                return

    def check_methods(self, node: nodes.ClassDef) -> None:
        for method in node.mymethods():
            self.check_result(method, method)
            if needs_action(method):
                self.add_message(
                    "missing-action-decorator",
                    node=method,
                    line=method.fromlineno,
                    args=(method.name,),
                )
        self.check_inherited_methods(node)

    def check_inherited_methods(self, node: nodes.ClassDef) -> None:
        seen = set(node.locals)
        for base in inherited_bases(node):
            methods = [
                method for method in base.mymethods() if method.name not in seen
            ]
            seen.update(base.locals)
            if base.qname() in {"builtins.object", SERVICE_BASE, CRUD_BASE} or (
                base.root() is node.root() and self.is_service(base)
            ):
                continue
            for method in methods:
                self.check_result(method, node)
                if needs_action(method):
                    self.add_message(
                        "missing-action-decorator",
                        node=node,
                        args=(method.name,),
                    )

    def check_result(
        self, method: nodes.FunctionDef, node: nodes.NodeNG
    ) -> None:
        if missing_action_return(method):
            self.add_message(
                "missing-action-result", node=node, args=(method.name,)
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
        if (
            owner is not None
            and owner in self.services
            and is_native_router(router)
        ):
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
        return is_service(node)

    visit_functiondef = check_order
    visit_asyncfunctiondef = check_order


def register(linter: PyLinter) -> None:
    linter.register_checker(InterfaceOrderChecker(linter))
    linter.register_checker(SyncDependencyCallChecker(linter))
    linter.register_checker(ReturnedStreamChecker(linter))
    linter.register_checker(GroupFactoryChecker(linter))
