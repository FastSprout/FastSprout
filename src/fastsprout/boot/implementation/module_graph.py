"""Render declared module dependencies as Graphviz DOT."""

import json
from collections import Counter
from html import escape
from importlib.metadata import Distribution
from itertools import product

from fastsprout.modular import Facadeable

from .cycle_regions import cycle_regions
from .inspection import module_selection
from .runtime import Boot
from .source_boundaries import source_boundaries
from .source_graph import SourceAnalysis, analyze_sources

__all__ = [
    "dependency_edge",
    "dependency_reference",
    "module_diagram",
    "module_graph",
    "unmatched_imports",
]


def unique_name(name: str, nodes: dict[str, str]) -> str:
    candidate = name
    index = 2
    while candidate in nodes:
        candidate = f"{name}#{index}"
        index += 1
    return candidate


def graph_data(
    boot: Boot,
) -> tuple[
    dict[str, str],
    list[tuple[str, str]],
    dict[str, set[str]],
    dict[str, Distribution],
]:
    graph, namespaces = module_selection(boot)
    selected = graph.collect()
    names: dict[type[Facadeable], str] = {}
    nodes: dict[str, str] = {}
    distributions: dict[str, Distribution] = {}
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
            package = graph.selected_package(owner)
            distributions[owner] = package.distribution
            roots[key].add(package.contract.module.partition(".")[0])
    nodes.update({f"namespace:{name}": name for name in namespaces})
    edges = sorted(
        (names[module.facade], names[dependency])
        for module in selected
        for dependency in graph.dependencies(module.facade)
    )
    return nodes, edges, roots, distributions


def module_graph(boot: Boot) -> str:
    """Describe declared consumer-to-provider dependencies without startup."""
    nodes, edges, roots, distributions = graph_data(boot)
    boundaries = source_boundaries(distributions)
    for key in roots:
        if key.startswith("distribution:"):
            roots[key].update(boundaries.roots.get(nodes[key], set()))
    analysis = analyze_sources(set().union(*roots.values()), boundaries)
    counts = Counter(root for items in roots.values() for root in items)
    attributed = {
        key: sources
        if not key.startswith("distribution:")
        or sources <= boundaries.roots.get(nodes[key], set())
        else set()
        for key, sources in roots.items()
    }
    lines = ["digraph modules {"]
    lines.extend(
        f"  {json.dumps(key, ensure_ascii=False)} [label={json.dumps(label, ensure_ascii=False)}];"
        for key, label in sorted(nodes.items())
    )
    lines.extend(
        dependency_edge(consumer, provider, attributed, counts, analysis)
        for consumer, provider in edges
    )
    lines.extend(unmatched_imports(attributed, counts, analysis, set(edges)))
    dependencies: dict[str, list[str]] = {node: [] for node in nodes}
    for consumer, provider in edges:
        dependencies[consumer].append(provider)
    for index, (members, cycle) in enumerate(cycle_regions(dependencies)):
        label = json.dumps(
            "Declared dependency cycle: "
            + " -> ".join(nodes[name] for name in cycle)
            + " (involved modules: "
            + ", ".join(nodes[name] for name in members)
            + ")",
            ensure_ascii=False,
        )
        lines.append(
            f'  "diagnostic:dependency-cycle:{index}" [label={label}, shape=note];'
        )
    lines.extend(analysis.lines)
    lines.extend(
        f'  {json.dumps(key, ensure_ascii=False)} -> {json.dumps(f"source:{root}", ensure_ascii=False)} [style=dotted, label="source"];'
        for key in sorted(roots)
        for root in sorted(roots[key])
    )
    return "\n".join((*lines, "}", ""))


def unmatched_imports(
    roots: dict[str, set[str]],
    counts: Counter[str],
    analysis: SourceAnalysis,
    declared: set[tuple[str, str]],
) -> list[str]:
    distributions = sorted(
        name for name in roots if name.startswith("distribution:")
    )
    return [
        f"  {json.dumps(source, ensure_ascii=False)} -> {json.dumps(target, ensure_ascii=False)} "
        '[style=dashed, label="source import; no active dependency", color=orange];'
        for source, target in product(distributions, repeat=2)
        if source != target
        and (source, target) not in declared
        and roots[source]
        and roots[target]
        and roots[source] | roots[target] <= analysis.available
        and all(counts[root] == 1 for root in roots[source] | roots[target])
        and any(
            (left, right) in analysis.imports
            for left in roots[source]
            for right in roots[target]
        )
    ]


def dependency_edge(
    consumer: str,
    provider: str,
    roots: dict[str, set[str]],
    counts: Counter[str],
    analysis: SourceAnalysis,
) -> str:
    left, right = roots[consumer], roots[provider]
    selected_roots = left | right
    label = ""
    if (
        left
        and right
        and selected_roots <= analysis.available
        and all(counts[root] == 1 for root in selected_roots)
    ):
        observed = any((a, b) in analysis.imports for a in left for b in right)
        status = (
            "observed source import"
            if observed
            else "no source import observed"
        )
        label = f" [label={json.dumps(status)}]"
    return f"  {json.dumps(consumer, ensure_ascii=False)} -> {json.dumps(provider, ensure_ascii=False)}{label};"


def dependency_reference(boot: Boot) -> str:
    """List declared module dependencies without inspecting imports."""
    nodes, edges, _, _ = graph_data(boot)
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
    nodes, edges, _, _ = graph_data(boot)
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
