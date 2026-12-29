"""Detect dataclasses used as actions or action groups."""

import astroid.nodes as nodes

from .interface_decorators import (
    ACTION_BASE,
    configured_decorator,
    decorator_path,
    inherited_bases,
    is_service,
    service_decorated,
)

__all__ = ["action_dataclass"]

DATACLASS_NAMES = {
    "dataclass",
    "typed_dataclass",
    "typed_pyd_dataclass",
    "typed_pydantic_dataclass",
}


def dataclass_decorator(node: nodes.ClassDef) -> nodes.NodeNG | None:
    if node.decorators is None:
        return None
    for decorator in node.decorators.nodes:
        call = configured_decorator(decorator)
        path, _ = decorator_path(call if call is not None else decorator)
        if (
            path[-1:]
            and path[-1] in DATACLASS_NAMES
            and (
                path[:2] == ("fastsprout", "core")
                or path[:-1] in {("dataclasses",), ("pydantic", "dataclasses")}
            )
        ):
            return decorator
    return None


def action_dataclass(node: nodes.ClassDef) -> nodes.NodeNG | None:
    bases = inherited_bases(node)
    for source in (node, *bases):
        decorator = dataclass_decorator(source)
        if decorator is not None:
            action = service_decorated(node) or is_service(node)
            if action or ACTION_BASE in {base.qname() for base in bases}:
                return decorator if source is node else node
    return None
