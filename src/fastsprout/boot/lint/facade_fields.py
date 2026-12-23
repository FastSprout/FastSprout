"""Check facade service declarations for activation problems."""

from collections.abc import Iterator

import astroid.nodes as nodes
from astroid.bases import BoundMethod, Instance
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import (
    decorated_with_property,
    only_required_for_messages,
)
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .dependency_resources import known_decorators
from .interface_decorators import inherited_bases, is_service, service_decorated
from .modular_actions import is_facade_class
from .namespace import MODULE_CLASS, call_facade
from .returned_stream import assigned_value
from .shared_facade import (
    class_capability,
    constructed_capability,
    independent_configuration,
    known_metaclass,
)

__all__ = ["FacadeFieldsChecker", "returned_values"]


def returned_value(
    value: nodes.NodeNG | None, method: nodes.FunctionDef
) -> nodes.NodeNG | None:
    seen: set[int] = set()
    while isinstance(value, nodes.Name) and id(value) not in seen:
        seen.add(id(value))
        assigned = assigned_value(value)
        if assigned is None or assigned.scope() is not method:
            return value
        value = assigned
    return value


def conditional_values(value: nodes.IfExp) -> tuple[nodes.NodeNG, ...]:
    if isinstance(value.test, nodes.Const):
        return (value.body if value.test.value else value.orelse,)
    return value.body, value.orelse


def returned_values(
    value: nodes.NodeNG | None, method: nodes.FunctionDef
) -> Iterator[nodes.NodeNG | None]:
    pending = [value]
    seen: set[int] = set()
    while pending:
        value = returned_value(pending.pop(), method)
        if value is None or id(value) in seen:
            yield value
            continue
        seen.add(id(value))
        if isinstance(value, nodes.IfExp):
            pending.extend(conditional_values(value))
        elif isinstance(value, nodes.NamedExpr):
            pending.append(value.value)
        else:
            yield value


def constructs_capability(value: nodes.NodeNG | None) -> bool:
    return (
        isinstance(value, nodes.Call)
        and isinstance(service := safe_infer(value.func), nodes.ClassDef)
        and (is_service(service) or constructed_capability(value))
    )


def constructs_capability_in_factory(value: nodes.NodeNG | None) -> bool:
    if not isinstance(value, nodes.Call):
        return False
    if isinstance(value.func, nodes.Attribute) and isinstance(
        safe_infer(value.func.expr), Instance
    ):
        return False
    factory = safe_infer(value.func)
    if isinstance(factory, BoundMethod) and isinstance(
        factory.bound, nodes.ClassDef
    ):
        factory = factory._proxied
    if (
        not isinstance(factory, nodes.FunctionDef)
        or isinstance(factory, nodes.AsyncFunctionDef)
        or not known_decorators(factory, action=False)
        or factory.is_generator()
    ):
        return False
    values = [
        item
        for result in factory.nodes_of_class(nodes.Return)
        if result.scope() is factory
        for item in returned_values(result.value, factory)
    ]
    return bool(values) and all(constructs_capability(item) for item in values)


def constructs_fresh_capability(method: nodes.FunctionDef) -> bool:
    return any(
        constructs_capability(value) or constructs_capability_in_factory(value)
        for result in method.nodes_of_class(nodes.Return)
        if result.scope() is method
        for value in returned_values(result.value, method)
    )


def direct_reference(value: nodes.NodeNG | None, seen: set[int]) -> bool:
    if isinstance(value, nodes.Attribute):
        return isinstance(safe_infer(value.expr), nodes.Module)
    if not isinstance(value, nodes.Name) or id(value) in seen:
        return False
    seen.add(id(value))
    _, bindings = value.lookup(value.name)
    if len(bindings) != 1:
        return False
    binding = bindings[0]
    if isinstance(binding, nodes.AssignName) and isinstance(
        statement := binding.parent, nodes.Assign | nodes.AnnAssign
    ):
        return direct_reference(statement.value, seen)
    return isinstance(binding, nodes.FunctionDef | nodes.ImportFrom)


def shared_function(value: nodes.NodeNG | None) -> bool:
    target = (
        safe_infer(value)
        if value is not None and direct_reference(value, set())
        else None
    )
    return (
        isinstance(target, nodes.FunctionDef)
        and isinstance(target.parent, nodes.Module)
        and service_decorated(target)
        and known_decorators(target, action=True)
    )


def shared_property(method: nodes.FunctionDef, facade: nodes.ClassDef) -> bool:
    args = [*(method.args.posonlyargs or ()), *(method.args.args or ())]
    if not args:
        return False
    return any(
        shared_function(value)
        or (
            isinstance(value, nodes.Attribute)
            and isinstance(value.expr, nodes.Name)
            and value.expr.name == args[0].name
            and class_capability(facade, value.attrname)
        )
        for result in method.nodes_of_class(nodes.Return)
        if result.scope() is method
        for value in returned_values(result.value, method)
    )


def has_custom_configuration(node: nodes.Call, facade: nodes.ClassDef) -> bool:
    return any(
        keyword.arg is None
        or (
            keyword.arg == "configure"
            and not independent_configuration(keyword.value, facade)
        )
        for keyword in node.keywords
    )


def facade_properties(facade: nodes.ClassDef) -> Iterator[nodes.FunctionDef]:
    seen: set[str] = set()
    for owner in (facade, *inherited_bases(facade)):
        for name, definitions in owner.locals.items():
            if name in seen:
                continue
            seen.add(name)
            method = next(
                (
                    item
                    for item in definitions
                    if isinstance(item, nodes.FunctionDef)
                    and decorated_with_property(item)
                ),
                None,
            )
            if method is not None:
                yield method


class FacadeFieldsChecker(BaseChecker):
    name = "fastsprout-facade-fields"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9540": (
                "Facade field %s uses a local service type that cannot be resolved at activation",
                "local-facade-service",
                "Declare the service at module scope or provide a service instance.",
            ),
            "E9542": (
                "Structural facade property %s constructs a new action or service",
                "fresh-facade-service",
                "Store the action or service in the facade instead of constructing it in a property.",
            ),
            "E9543": (
                "Structural facade property %s exposes a shared action or service",
                "shared-facade-action",
                "Use a Facade subclass for function actions, or store a separate service or class action on each facade instance.",
            ),
        }

    @only_required_for_messages("fresh-facade-service", "shared-facade-action")
    def visit_call(self, node: nodes.Call) -> None:
        constructor = safe_infer(node.func)
        if not (
            isinstance(constructor, nodes.ClassDef)
            and constructor.qname() == MODULE_CLASS
            and (facade := call_facade(node)) is not None
            and not is_facade_class(facade, set())
            and known_metaclass(facade)
            and not has_custom_configuration(node, facade)
        ):
            return
        for method in facade_properties(facade):
            location = method if method.root() is node.root() else node
            if self.linter.is_message_enabled(
                "fresh-facade-service"
            ) and constructs_fresh_capability(method):
                self.add_message(
                    "fresh-facade-service", node=location, args=(method.name,)
                )
            if self.linter.is_message_enabled(
                "shared-facade-action"
            ) and shared_property(method, facade):
                self.add_message(
                    "shared-facade-action", node=location, args=(method.name,)
                )

    @only_required_for_messages("local-facade-service")
    def visit_annassign(self, node: nodes.AnnAssign) -> None:
        annotation = node.annotation
        owner = node.parent
        if not (
            node.value is None
            and isinstance(node.target, nodes.AssignName)
            and isinstance(owner, nodes.ClassDef)
            and isinstance(owner.parent, nodes.FunctionDef)
            and is_facade_class(owner, set())
            and all(
                node.target.name not in base.instance_attrs
                for base in (owner, *inherited_bases(owner))
            )
        ):
            return
        if isinstance(annotation, nodes.Const) and isinstance(
            annotation.value, str
        ):
            name = annotation.value
        elif isinstance(annotation, nodes.Name) and (
            "annotations" in node.root().future_imports
        ):
            name = annotation.name
        else:
            return
        scope, definitions = owner.parent.lookup(name)
        if (
            scope is owner.parent
            and name not in node.root().locals
            and len(definitions) == 1
            and isinstance(service := definitions[0], nodes.ClassDef)
            and is_service(service)
        ):
            self.add_message(
                "local-facade-service", node=node, args=(node.target.name,)
            )
