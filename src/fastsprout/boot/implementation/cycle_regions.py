"""Find cyclic import regions without enumerating every possible cycle."""

from collections.abc import Iterator
from graphlib import CycleError, TopologicalSorter

__all__ = ["cycle_regions"]


def finish_order(graph: dict[str, list[str]]) -> list[str]:
    seen: set[str] = set()
    order: list[str] = []
    for start in sorted(graph):
        stack = [(start, False)]
        while stack:
            node, finished = stack.pop()
            if finished:
                order.append(node)
            elif node not in seen:
                seen.add(node)
                stack.append((node, True))
                stack.extend((item, False) for item in reversed(graph[node]))
    return order


def reverse_graph(graph: dict[str, list[str]]) -> dict[str, list[str]]:
    reverse: dict[str, list[str]] = {node: [] for node in graph}
    for node, imports in graph.items():
        for imported in imports:
            reverse[imported].append(node)
    return reverse


def visit(start: str, graph: dict[str, list[str]], seen: set[str]) -> set[str]:
    component: set[str] = set()
    pending = [start]
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            component.add(node)
            pending.extend(graph[node])
    return component


def components(graph: dict[str, list[str]]) -> Iterator[set[str]]:
    """Use iterative Kosaraju traversal to avoid recursion limits."""
    reverse = reverse_graph(graph)
    seen: set[str] = set()
    for start in reversed(finish_order(graph)):
        if start in seen:
            continue
        yield visit(start, reverse, seen)


def cycle_regions(
    graph: dict[str, list[str]],
) -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    """Return each cyclic region and one example path in import direction."""
    regions: list[tuple[tuple[str, ...], tuple[str, ...]]] = []
    for component in components(graph):
        if len(component) < 2:
            node = next(iter(component))
            if node in graph[node]:
                regions.append(((node,), (node, node)))
            continue
        sorter = TopologicalSorter(
            {
                node: [item for item in graph[node] if item in component]
                for node in sorted(component)
            }
        )
        try:
            sorter.prepare()
        except CycleError as error:
            path = tuple(
                reversed(
                    [item for item in error.args[1] if isinstance(item, str)]
                )
            )
            regions.append((tuple(sorted(component)), path))
    return sorted(regions)
