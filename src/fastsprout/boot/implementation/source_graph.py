"""Render imports observed in selected source packages."""

import json
import sys
from collections.abc import Iterable
from importlib.machinery import ModuleSpec
from importlib.util import find_spec
from pathlib import Path
from typing import NamedTuple

from grimp import ImportGraph, build_graph
from grimp.exceptions import GrimpException, SourceSyntaxError

from fastsprout.core import FastSproutError

from .cycle_regions import cycle_regions
from .facade_imports import unexported_facade_import
from .single_module_graph import scan_single_module
from .source_boundaries import SourceBoundaries

__all__ = ["SourceAnalysis", "analyze_sources", "source_graph"]


class SourceAnalysis(NamedTuple):
    lines: list[str]
    available: set[str]
    imports: set[tuple[str, str]]


def module_spec(name: str) -> ModuleSpec | None:
    try:
        return find_spec(name)
    except (ImportError, ValueError):
        return None


def source_package(name: str) -> bool:
    spec = module_spec(name)
    return (
        spec is not None
        and spec.submodule_search_locations is not None
        and (
            spec.origin is None
            or (spec.origin.endswith(".py") and Path(spec.origin).is_file())
        )
    )


def source_file(name: str) -> Path | None:
    spec = module_spec(name)
    if (
        spec is not None
        and spec.submodule_search_locations is None
        and spec.origin is not None
        and spec.origin.endswith(".py")
        and Path(spec.origin).is_file()
    ):
        return Path(spec.origin)
    return None


def possible_violation(
    graph: ImportGraph,
    importer: str,
    imported: str,
    roots: set[str],
    boundaries: SourceBoundaries | None,
    locations: set[int],
) -> bool:
    if boundaries is None:
        return False
    left = boundaries.owners.get(importer, set())
    right = boundaries.owners.get(imported, set())
    if len(left) != 1 or len(right) != 1 or left == right:
        return False
    if imported in boundaries.facades:
        paths = boundaries.paths.get(importer, set())
        return (
            len(paths) == 1
            and (path := next(iter(paths))).is_file()
            and unexported_facade_import(path, imported, locations)
        )
    return not (
        imported in boundaries.packages
        and (
            not selected(imported, roots) or graph.is_module_squashed(imported)
        )
    )


def source_edges(
    graph: ImportGraph, roots: set[str], boundaries: SourceBoundaries | None
) -> Iterable[str]:
    for importer in sorted(
        name for name in graph.modules if selected(name, roots)
    ):
        for imported in source_imports(graph, importer):
            if (
                not selected(imported, roots)
                and imported in sys.stdlib_module_names
            ):
                continue
            details = graph.get_import_details(
                importer=importer, imported=imported
            )
            lines = ", ".join(
                str(line)
                for line in sorted({item["line_number"] for item in details})
            )
            source = json.dumps(f"source:{importer}", ensure_ascii=False)
            kind = "source" if selected(imported, roots) else "external"
            target = json.dumps(f"{kind}:{imported}", ensure_ascii=False)
            violation = possible_violation(
                graph,
                importer,
                imported,
                roots,
                boundaries,
                {item["line_number"] for item in details},
            )
            label = json.dumps(
                f"line {lines}"
                + ("; possible facade violation" if violation else ""),
                ensure_ascii=False,
            )
            color = ", color=red" if violation else ""
            yield f"    {source} -> {target} [style=dashed, label={label}{color}];"
    selected_modules = sorted(
        name for name in graph.modules if selected(name, roots)
    )
    selected_names = set(selected_modules)
    dependencies = {
        name: [
            item
            for item in source_imports(graph, name)
            if item in selected_names
        ]
        for name in selected_modules
    }
    for index, (members, cycle) in enumerate(cycle_regions(dependencies)):
        label = json.dumps(
            "Source import cycle: "
            + " -> ".join(cycle)
            + " (involved modules: "
            + ", ".join(members)
            + ")",
            ensure_ascii=False,
        )
        yield f'    "diagnostic:import-cycle:{index}" [label={label}, shape=note];'


def source_imports(graph: ImportGraph, name: str) -> list[str]:
    return sorted(graph.find_modules_directly_imported_by(name) - {name})


def selected(name: str, roots: set[str]) -> bool:
    return name.partition(".")[0] in roots


def external_node(name: str) -> str:
    status = "external" if module_spec(name) else "not found"
    key = json.dumps(f"external:{name}", ensure_ascii=False)
    label = json.dumps(f"{name} ({status})", ensure_ascii=False)
    return f"    {key} [label={label}, shape=note];"


def package_graph(packages: list[str]) -> ImportGraph:
    try:
        return (
            build_graph(
                packages[0],
                *packages[1:],
                include_external_packages=True,
                cache_dir=None,
            )
            if packages
            else ImportGraph()
        )
    except SourceSyntaxError as error:
        raise FastSproutError(
            f"Cannot analyze module imports: {error.filename}:{error.lineno}"
        ) from error
    except (GrimpException, OSError, ValueError) as error:
        raise FastSproutError(
            f"Cannot analyze module imports: {error}"
        ) from error


def imports_graph(
    packages: list[str], files: dict[str, Path], roots: set[str]
) -> ImportGraph:
    graph = package_graph(packages)
    for name in files:
        if name not in graph.modules:
            graph.add_module(name)
    for name, path in files.items():
        scan_single_module(graph, name, path, roots)
    return graph


def analyze_sources(
    roots: set[str], boundaries: SourceBoundaries | None = None
) -> SourceAnalysis:
    if not roots:
        return SourceAnalysis([], set(), set())
    packages = sorted(name for name in roots if source_package(name))
    files = {
        name: path
        for name in sorted(roots)
        if (path := source_file(name)) is not None
    }
    missing = roots.difference(packages, files)
    lines = [
        "  subgraph cluster_imports {",
        '    label="Observed imports";',
    ]
    observed: set[tuple[str, str]] = set()
    if packages or files:
        graph = imports_graph(packages, files, roots)
        observed.update(
            (importer.partition(".")[0], imported.partition(".")[0])
            for importer in graph.modules
            if selected(importer, roots)
            for imported in source_imports(graph, importer)
            if selected(imported, roots)
        )
        lines.extend(
            f"    {json.dumps(f'source:{name}', ensure_ascii=False)} [label={json.dumps(name, ensure_ascii=False)}];"
            for name in sorted(graph.modules)
            if selected(name, roots) and name not in missing
        )
        lines.extend(
            external_node(name)
            for name in sorted(graph.modules)
            if not selected(name, roots) and name not in sys.stdlib_module_names
        )
        lines.extend(source_edges(graph, roots, boundaries))
    lines.extend(
        f"    {json.dumps(f'source:{name}', ensure_ascii=False)} [label={json.dumps(f'{name} (source analysis unavailable)', ensure_ascii=False)}, shape=note];"
        for name in sorted(missing)
    )
    return SourceAnalysis([*lines, "  }"], roots - missing, observed)


def source_graph(roots: set[str]) -> list[str]:
    return analyze_sources(roots).lines
