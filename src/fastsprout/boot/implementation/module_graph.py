"""Render declared module dependencies as Graphviz DOT."""

import json
from html import escape

from fastsprout.modular import Facadeable

from .inspection import module_selection
from .runtime import Boot
from .source_graph import source_graph

__all__ = ["dependency_reference", "module_diagram", "module_graph"]


def unique_name(name: str, nodes: dict[str, str]) -> str:
    candidate = name
    index = 2
    while candidate in nodes:
        candidate = f"{name}#{index}"
        index += 1
    return candidate


def graph_data(
    boot: Boot,
) -> tuple[dict[str, str], list[tuple[str, str]], dict[str, set[str]]]:
    graph, namespaces = module_selection(boot)
    selected = graph.order()
    names: dict[type[Facadeable], str] = {}
    nodes: dict[str, str] = {}
    roots = {
        f"namespace:{name}": {name.partition(".")[0]} for name in namespaces
    }
    for module in selected:
        facade = module.facade
        owner = graph.owner(facade)
        name = (
            f"distribution:{owner}"
            if owner
            else f"facade:{facade.__module__}.{facade.__qualname__}"
        )
        key = unique_name(name, nodes)
        names[facade] = key
        nodes[key] = name.partition(":")[2]
        roots[key] = set()
        if "<locals>" not in facade.__qualname__:
            roots[key].add(facade.__module__.partition(".")[0])
        if owner:
            roots[key].add(
                graph.selected_package(owner).contract.module.partition(".")[0]
            )
    nodes.update({f"namespace:{name}": name for name in namespaces})
    edges = sorted(
        (names[module.facade], names[dependency])
        for module in selected
        for dependency in graph.dependencies(module.facade)
    )
    return nodes, edges, roots


def module_graph(boot: Boot) -> str:
    """Describe declared consumer-to-provider dependencies without startup."""
    nodes, edges, roots = graph_data(boot)
    lines = ["digraph modules {"]
    lines.extend(
        f"  {json.dumps(key, ensure_ascii=False)} [label={json.dumps(label, ensure_ascii=False)}];"
        for key, label in sorted(nodes.items())
    )
    lines.extend(
        f"  {json.dumps(consumer, ensure_ascii=False)} -> {json.dumps(provider, ensure_ascii=False)};"
        for consumer, provider in edges
    )
    lines.extend(source_graph(set().union(*roots.values())))
    lines.extend(
        f'  {json.dumps(key, ensure_ascii=False)} -> {json.dumps(f"source:{root}", ensure_ascii=False)} [style=dotted, label="source"];'
        for key in sorted(roots)
        for root in sorted(roots[key])
    )
    return "\n".join((*lines, "}", ""))


def dependency_reference(boot: Boot) -> str:
    """List declared module dependencies without inspecting imports."""
    nodes, edges, _ = graph_data(boot)
    dependencies = (
        "".join(
            f"- `{nodes[source]}` -> `{nodes[target]}`\n"
            for source, target in edges
        )
        if edges
        else "No declared dependencies found.\n"
    )
    return (
        "Declared module dependencies (consumer -> provider):\n\n"
        f"{dependencies}\nNamespace imports are not analyzed.\n"
    )


def module_diagram(boot: Boot) -> str:
    """Render the same declared dependencies as a Mermaid diagram."""
    nodes, edges, _ = graph_data(boot)
    if not nodes:
        return ""
    identifiers = {key: f"n{index}" for index, key in enumerate(sorted(nodes))}
    lines = ["flowchart TD"]
    lines.extend(
        f'  {identifiers[key]}["{escape(label)}"]'
        for key, label in sorted(nodes.items())
    )
    lines.extend(
        f"  {identifiers[consumer]} --> {identifiers[provider]}"
        for consumer, provider in edges
    )
    return "\n".join((*lines, ""))
