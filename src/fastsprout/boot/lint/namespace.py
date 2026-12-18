"""Check ownership of interface actions declared beside multiple modules."""

from collections.abc import Iterator
from pathlib import Path

import astroid.nodes as nodes
from astroid.bases import Instance
from astroid.exceptions import AstroidError
from astroid.manager import AstroidManager
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import decorated_with_property
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .modular_actions import interface_decorated
from .namespace_imports import attribute_calls, imported_calls, same_project

__all__ = ["NamespaceOwnershipChecker"]

MODULE_CLASS = "fastsprout.modular.implementation.module.Module"
NAMESPACE_METHOD = f"{MODULE_CLASS}.from_namespace"


def declared_facades(module: nodes.Module) -> set[nodes.ClassDef]:
    facades = {
        facade
        for call in declared_calls(module)
        if isinstance(facade := call_facade(call), nodes.ClassDef)
    }
    for call in imported_calls(module):
        if isinstance(
            facade := call_facade(call), nodes.ClassDef
        ) and same_project(module, facade.root()):
            facades.add(facade)
    return facades


def declared_calls(module: nodes.Module) -> Iterator[nodes.Call]:
    bindings: dict[str, nodes.NodeNG] = {}
    for statement in module.body:
        if isinstance(statement, nodes.AnnAssign):
            pairs = ((statement.target, statement.value),)
        elif isinstance(statement, nodes.Assign):
            value = statement.value
            if (
                len(statement.targets) == 1
                and isinstance(statement.targets[0], nodes.Tuple | nodes.List)
                and isinstance(value, nodes.Tuple | nodes.List)
                and len(statement.targets[0].elts) == len(value.elts)
            ):
                pairs = zip(statement.targets[0].elts, value.elts, strict=True)
            else:
                pairs = ((target, value) for target in statement.targets)
        else:
            continue
        bindings.update(
            [
                (
                    target.name,
                    bindings.get(value.name, value)
                    if isinstance(value, nodes.Name)
                    else value,
                )
                for target, value in pairs
                if isinstance(target, nodes.AssignName)
                and isinstance(value, nodes.NodeNG)
            ]
        )
    calls = [
        value for value in bindings.values() if isinstance(value, nodes.Call)
    ]
    calls.extend(
        call
        for value in bindings.values()
        for call in attribute_calls(module, value)
        if isinstance(facade := call_facade(call), nodes.ClassDef)
        and same_project(module, facade.root())
    )
    yield from dict.fromkeys(calls)


def call_facade(call: nodes.Call) -> nodes.ClassDef | None:
    constructor = safe_infer(call.func)
    argument = call_argument(call, "facade")
    facade = safe_infer(argument) if argument is not None else None
    if (
        isinstance(constructor, nodes.ClassDef)
        and constructor.qname() == MODULE_CLASS
        and isinstance(facade, nodes.ClassDef)
    ):
        return facade
    return custom_facade(call)


def call_argument(call: nodes.Call, name: str) -> nodes.NodeNG | None:
    if call.args:
        return call.args[0]
    return next(
        (item.value for item in call.keywords if item.arg == name), None
    )


def custom_facade(call: nodes.Call) -> nodes.ClassDef | None:
    value = safe_infer(call)
    if not isinstance(value, Instance):
        return None
    try:
        for field in ("facade", "settings", "configure", "__help__"):
            value.getattr(field)
        facade = next(value.igetattr("facade"), None)
    except AstroidError:
        return None
    return facade if isinstance(facade, nodes.ClassDef) else None


def declared_namespaces(module: nodes.Module) -> int:
    count = 0
    for value in declared_calls(module):
        constructor = safe_infer(value.func)
        name = call_argument(value, "namespace")
        if (
            isinstance(constructor, nodes.FunctionDef)
            and constructor.qname() == NAMESPACE_METHOD
            and (
                (isinstance(name, nodes.Name) and name.name == "__name__")
                or (isinstance(name, nodes.Const) and name.value == module.name)
            )
        ):
            count += 1
    return count


def ancestor_modules(
    module: nodes.Module, *, stop_at_project: bool = False
) -> Iterator[nodes.Module]:
    if not isinstance(module.file, str):
        return
    path = Path(module.file)
    directory = (
        path.parent.parent if path.name == "__init__.py" else path.parent
    )
    manager = AstroidManager()
    while (initializer := directory / "__init__.py").is_file():
        try:
            parent = manager.ast_from_file(str(initializer), source=True)
        except AstroidError:
            return
        yield parent
        if stop_at_project and (directory / "pyproject.toml").is_file():
            return
        directory = directory.parent


def ancestor_namespace(module: nodes.Module) -> bool:
    return any(
        declared_namespaces(parent) for parent in ancestor_modules(module)
    )


def ancestor_facades(module: nodes.Module) -> set[nodes.ClassDef]:
    return set().union(
        *(
            declared_facades(parent)
            for parent in ancestor_modules(module, stop_at_project=True)
        )
    )


def module_owners(module: nodes.Module) -> tuple[set[nodes.ClassDef], int]:
    facades = declared_facades(module)
    owners = len(facades) + declared_namespaces(module)
    if owners == 0:
        facades = ancestor_facades(module)
        local = {item for item in facades if item.root().name == module.name}
        owners = len(local or facades)
    return facades, owners


def field_expressions(
    statement: nodes.NodeNG,
) -> tuple[nodes.NodeNG | None, ...]:
    if isinstance(statement, nodes.Assign):
        return (statement.value,)
    if isinstance(statement, nodes.AnnAssign):
        return (statement.annotation, statement.value)
    if isinstance(statement, nodes.FunctionDef) and decorated_with_property(
        statement
    ):
        return (statement.returns,)
    return ()


def exposed_actions(facades: set[nodes.ClassDef]) -> set[nodes.NodeNG]:
    result: set[nodes.NodeNG] = set()
    pending = list(facades)
    seen: set[nodes.ClassDef] = set()
    while pending:
        group = pending.pop()
        if group in seen:
            continue
        seen.add(group)
        for item in referenced_fields(group):
            result.add(item)
            if isinstance(item, nodes.ClassDef) and item.root() is group.root():
                pending.append(item)
    return result


def referenced_fields(group: nodes.ClassDef) -> Iterator[nodes.NodeNG]:
    for statement in group.body:
        for expression in field_expressions(statement):
            if expression is not None:
                yield from referenced(expression, set())


def referenced(
    expression: nodes.NodeNG, seen: set[nodes.NodeNG]
) -> set[nodes.NodeNG]:
    if expression in seen:
        return set()
    seen.add(expression)
    result = references_in(expression, seen)
    if isinstance(inferred := safe_infer(expression), nodes.NodeNG):
        result.add(inferred)
    return result


def references_in(
    expression: nodes.NodeNG, seen: set[nodes.NodeNG]
) -> set[nodes.NodeNG]:
    result: set[nodes.NodeNG] = set()
    if isinstance(expression, nodes.Name):
        result.update(referenced_name(expression, seen))
    elif isinstance(expression, nodes.Call):
        for argument in expression.args:
            result.update(referenced(argument, seen))
    return result


def referenced_name(
    name: nodes.Name, seen: set[nodes.NodeNG]
) -> set[nodes.NodeNG]:
    _, bindings = name.lookup(name.name)
    result: set[nodes.NodeNG] = set()
    for binding in bindings:
        if isinstance(binding, nodes.ClassDef | nodes.FunctionDef):
            result.add(binding)
        elif isinstance(binding, nodes.AssignName) and isinstance(
            binding.parent, nodes.Assign | nodes.AnnAssign
        ):
            value = binding.parent.value
            if value is not None:
                result.update(referenced(value, seen))
    return result


class NamespaceOwnershipChecker(BaseChecker):
    name = "fastsprout-namespace-ownership"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9517": (
                "Interface declaration %r has multiple possible module owners",
                "ambiguous-module-action",
                "Declare the action in a namespace owned by one module. Use a facade only for capabilities shared with other modules.",
            )
        }

    def visit_module(self, node: nodes.Module) -> None:
        declarations = [
            item
            for item in node.body
            if isinstance(item, nodes.FunctionDef | nodes.ClassDef)
            and interface_decorated(item)
        ]
        if not declarations:
            return
        facades, owners = module_owners(node)
        if owners < 2 and not (owners and ancestor_namespace(node)):
            return
        exposed = exposed_actions(facades)
        exposed_names = {
            item.qname()
            for item in exposed
            if isinstance(item, nodes.ClassDef | nodes.FunctionDef)
        }
        for declaration in declarations:
            if declaration.qname() not in exposed_names:
                self.add_message(
                    "ambiguous-module-action",
                    node=declaration,
                    args=(declaration.name,),
                )
