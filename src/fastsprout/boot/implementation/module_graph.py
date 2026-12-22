"""Render declared module dependencies as Graphviz DOT."""

import json

from fastsprout.modular import Facadeable

from .inspection import module_selection
from .runtime import Boot

__all__ = ["module_graph"]


def module_graph(boot: Boot) -> str:
    """Describe declared consumer-to-provider dependencies without startup."""
    graph, namespaces = module_selection(boot)
    selected = graph.order()
    names: dict[type[Facadeable], str] = {}
    for module in selected:
        facade = module.facade
        owner = graph.owner(facade)
        names[facade] = (
            f"distribution:{owner}"
            if owner
            else f"facade:{facade.__module__}.{facade.__qualname__}"
        )
    nodes = {name: name.partition(":")[2] for name in names.values()}
    nodes.update({f"namespace:{name}": name for name in namespaces})
    edges = sorted(
        (names[module.facade], names[dependency])
        for module in selected
        for dependency in graph.dependencies(module.facade)
    )
    lines = ["digraph modules {"]
    lines.extend(
        f"  {json.dumps(key, ensure_ascii=False)} [label={json.dumps(label, ensure_ascii=False)}];"
        for key, label in sorted(nodes.items())
    )
    lines.extend(
        f"  {json.dumps(consumer, ensure_ascii=False)} -> {json.dumps(provider, ensure_ascii=False)};"
        for consumer, provider in edges
    )
    return "\n".join((*lines, "}", ""))
