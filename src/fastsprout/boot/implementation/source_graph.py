"""Render statically observed imports between selected source packages."""

import json
from collections.abc import Iterable
from graphlib import CycleError, TopologicalSorter
from importlib.util import find_spec
from pathlib import Path

from grimp import ImportGraph, build_graph
from grimp.exceptions import GrimpException, SourceSyntaxError

from fastsprout.core import FastSproutError

__all__ = ["source_graph"]


def source_package(name: str) -> bool:
    try:
        spec = find_spec(name)
    except (ImportError, ValueError):
        return False
    return (
        spec is not None
        and spec.submodule_search_locations is not None
        and (
            spec.origin is None
            or (spec.origin.endswith(".py") and Path(spec.origin).is_file())
        )
    )


def source_edges(graph: ImportGraph) -> Iterable[str]:
    for importer in sorted(graph.modules):
        for imported in sorted(
            graph.find_modules_directly_imported_by(importer)
        ):
            details = graph.get_import_details(
                importer=importer, imported=imported
            )
            lines = ", ".join(
                str(line)
                for line in sorted({item["line_number"] for item in details})
            )
            source = json.dumps(f"source:{importer}", ensure_ascii=False)
            target = json.dumps(f"source:{imported}", ensure_ascii=False)
            label = json.dumps(f"line {lines}", ensure_ascii=False)
            yield f"    {source} -> {target} [style=dashed, label={label}];"
    if has_source_cycle(graph):
        yield '    "diagnostic:import-cycle" [label="Source import cycle detected", shape=note];'


def has_source_cycle(graph: ImportGraph) -> bool:
    sorter = TopologicalSorter(
        {
            name: graph.find_modules_directly_imported_by(name)
            for name in graph.modules
        }
    )
    try:
        sorter.prepare()
    except CycleError:
        return True
    return False


def source_graph(roots: set[str]) -> list[str]:
    if not roots:
        return []
    packages = sorted(name for name in roots if source_package(name))
    missing = roots.difference(packages)
    lines = [
        "  subgraph cluster_imports {",
        '    label="Observed imports among selected packages";',
    ]
    if packages:
        try:
            graph = build_graph(packages[0], *packages[1:], cache_dir=None)
        except SourceSyntaxError as error:
            raise FastSproutError(
                f"Cannot analyze module imports: {error.filename}:{error.lineno}"
            ) from error
        except (GrimpException, OSError, ValueError) as error:
            raise FastSproutError(
                f"Cannot analyze module imports: {error}"
            ) from error
        lines.extend(
            f"    {json.dumps(f'source:{name}', ensure_ascii=False)} [label={json.dumps(name, ensure_ascii=False)}];"
            for name in sorted(graph.modules)
        )
        lines.extend(source_edges(graph))
    lines.extend(
        f"    {json.dumps(f'source:{name}', ensure_ascii=False)} [label={json.dumps(f'{name} (source analysis unavailable)', ensure_ascii=False)}, shape=note];"
        for name in sorted(missing)
    )
    return [*lines, "  }"]
