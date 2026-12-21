"""Resolve FastSprout interface decorator names and aliases."""

import astroid.nodes as nodes
from astroid.exceptions import AstroidError, TooManyLevelsError
from astroid.util import safe_infer
from pylint.checkers.utils import decorated_with_property

from fastsprout.interfaces.rest.rules import REST_MODES

__all__ = [
    "CRUD_BASE",
    "RANK",
    "ROUTER_PATHS",
    "SERVICE_BASE",
    "configured_decorator",
    "decorator_path",
    "imported_symbol",
    "inferred_bases",
    "inherited_bases",
    "inherits_datas",
    "interface_name",
    "is_service",
    "missing_action_return",
    "needs_action",
    "rest_mode",
    "service_decorated",
    "service_decorator",
    "slotted_dataclass_order",
]

ORDER = ("all_in", "rest", "web", "grpc", "cli", "mcp", "tui", "events")
CRUD_BASE = "fastsprout.actions.service.datas.implementation.service.DataS"
SERVICE_BASE = "fastsprout.actions.service.simple_service.Service"
ACTION_BASE = "fastsprout.actions.action.class_action.Action"
FACADE_BASE = "fastsprout.modular.implementation.facade.Facade"
RANK = {name: index for index, name in enumerate(ORDER)}
NAMESPACE = ("fastsprout", "interfaces")
DATACLASS = ("dataclasses", "dataclass")
ROUTER_PATHS = {
    ("fastsprout", "interfaces", "rest", "APIRouter"),
    ("fastapi", "APIRouter"),
    ("fastapi", "routing", "APIRouter"),
}


def imported_symbol(node: nodes.NodeNG, module: str, symbol: str) -> bool:
    if isinstance(node, nodes.Attribute):
        return (
            node.attrname == symbol
            and isinstance(source := safe_infer(node.expr), nodes.Module)
            and source.name == module
        )
    if not isinstance(node, nodes.Name):
        return False
    _, bindings = node.lookup(node.name)
    return (
        len(bindings) == 1
        and isinstance(binding := bindings[0], nodes.ImportFrom)
        and binding.modname == module
        and any(
            original == symbol and (alias or original) == node.name
            for original, alias in binding.names
        )
    )


def configured_decorator(decorator: nodes.NodeNG) -> nodes.Call | None:
    seen: set[int] = set()
    target: nodes.NodeNG | None = decorator
    while isinstance(target, nodes.Name):
        _, bindings = target.lookup(target.name)
        if len(bindings) != 1 or not isinstance(bindings[0], nodes.AssignName):
            return None
        binding = bindings[0]
        if id(binding) in seen or not isinstance(
            binding.parent, nodes.Assign | nodes.AnnAssign
        ):
            return None
        seen.add(id(binding))
        target = binding.parent.value
    return target if isinstance(target, nodes.Call) else None


def inferred_bases(node: nodes.ClassDef) -> set[nodes.ClassDef]:
    return {
        target
        for base in node.bases
        if isinstance(
            target := safe_infer(
                base.value if isinstance(base, nodes.Subscript) else base
            ),
            nodes.ClassDef,
        )
    }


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


def slotted_dataclass_order(node: nodes.Decorators) -> nodes.NodeNG | None:
    slotted = None
    for decorator in node.nodes:
        call = configured_decorator(decorator)
        if call is not None and decorator_path(call)[0] == DATACLASS:
            options = {keyword.arg: keyword.value for keyword in call.keywords}
            slots = options.get("slots")
            weakref = options.get("weakref_slot")
            if (
                None not in options
                and isinstance(slots, nodes.Const)
                and slots.value is True
                and (weakref is None or weakref.as_string() == "False")
            ):
                slotted = decorator
        elif slotted is not None and service_decorator(
            *decorator_path(decorator)
        ):
            return slotted
    return None


def service_decorated(node: nodes.ClassDef | nodes.FunctionDef) -> bool:
    return node.decorators is not None and any(
        service_decorator(*decorator_path(decorator))
        for decorator in node.decorators.nodes
    )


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


def needs_action(method: nodes.FunctionDef) -> bool:
    return (
        not method.name.startswith("_")
        and not decorated_with_property(method)
        and not service_decorated(method)
    )


def inherited_bases(node: nodes.ClassDef) -> list[nodes.ClassDef]:
    try:
        return node.mro()[1:]
    except AstroidError:
        return []


def missing_action_return(method: nodes.FunctionDef) -> bool:
    return (
        method.returns is None
        and method.decorators is not None
        and any(
            path[:2] == ("fastsprout", "actions") and path[-1] == "action"
            for decorator in method.decorators.nodes
            for path, _ in (decorator_path(decorator),)
        )
    )
