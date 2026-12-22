"""Add imports from standalone Python source files to a Grimp graph."""

import ast
import tokenize
from collections.abc import Iterator
from pathlib import Path

from grimp import ImportGraph

from fastsprout.core import FastSproutError

__all__ = ["read_source", "scan_single_module"]


def imported_names(node: ast.Import | ast.ImportFrom) -> Iterator[str]:
    if isinstance(node, ast.Import):
        yield from (alias.name for alias in node.names)
    elif node.level == 0 and node.module:
        for alias in node.names:
            yield (
                node.module
                if alias.name == "*"
                else f"{node.module}.{alias.name}"
            )


def target_module(name: str, graph: ImportGraph, roots: set[str]) -> str:
    root = name.partition(".")[0]
    if root not in roots:
        return root
    while name not in graph.modules and "." in name:
        name = name.rpartition(".")[0]
    return name


def read_source(path: Path) -> tuple[str, ast.Module]:
    try:
        with tokenize.open(path) as source_file:
            source = source_file.read()
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as error:
        location = f"{path}:{error.lineno}" if error.lineno else str(path)
        raise FastSproutError(
            f"Cannot analyze module imports: {location}"
        ) from error
    except (OSError, UnicodeError, LookupError) as error:
        raise FastSproutError(
            f"Cannot analyze module imports: {path}: {error}"
        ) from error
    return source, tree


def scan_single_module(
    graph: ImportGraph, name: str, path: Path, roots: set[str]
) -> None:
    """Record absolute imports without executing the inspected file."""
    source, tree = read_source(path)
    lines = source.splitlines()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            for imported in imported_names(node):
                graph.add_import(
                    importer=name,
                    imported=target_module(imported, graph, roots),
                    line_number=node.lineno,
                    line_contents=lines[node.lineno - 1],
                )
