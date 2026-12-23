"""Check explicit imports against an already-loaded facade's exports."""

import ast
import sys
from pathlib import Path
from types import ModuleType

from .single_module_graph import read_source

__all__ = ["unexported_facade_import"]


def unexported_facade_import(
    source: Path, facade: str, locations: set[int]
) -> bool:
    module = sys.modules.get(facade)
    if type(module) is not ModuleType:
        return False
    exports: object = vars(module).get("__all__")
    if (
        type(exports) not in (list, tuple)
        or not isinstance(exports, list | tuple)
        or not all(type(item) is str for item in exports)
    ):
        return False
    _, tree = read_source(source)
    return any(
        isinstance(node, ast.ImportFrom)
        and node.level == 0
        and node.module == facade
        and node.lineno in locations
        and any(
            alias.name != "*" and alias.name not in exports
            for alias in node.names
        )
        for node in ast.walk(tree)
    )
