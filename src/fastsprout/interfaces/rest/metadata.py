"""Generate optional OpenAPI metadata before packaging a module."""

import ast
import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from textwrap import dedent
from types import FunctionType, ModuleType

from fastsprout.interfaces.common.implementation.callable import (
    original_function,
)
from fastsprout.interfaces.common.implementation.metadata import (
    code_fingerprints,
    documentation_file,
)
from fastsprout.interfaces.common.implementation.source import function_source

from .implementation.exception import source_exception_cases

__all__ = ["write_exception_docs"]


def local_class_members(member: object, module: str) -> Iterable[object]:
    if not issubclass(type(member), type):
        return ()
    namespace = type.__dict__["__dict__"].__get__(member)
    return namespace.values() if namespace.get("__module__") == module else ()


def module_functions(module: ModuleType) -> Iterator[FunctionType]:
    pending = list(vars(module).values())
    seen: set[int] = set()
    while pending:
        member = pending.pop()
        if id(member) in seen:
            continue
        seen.add(id(member))
        pending.extend(local_class_members(member, module.__name__))
        function = original_function(
            member.__func__
            if type(member) is classmethod or type(member) is staticmethod
            else member
        )
        if function is not None and function.__module__ == module.__name__:
            yield function


def source_description(source: str) -> str | None:
    try:
        tree = compile(
            dedent(source),
            "<action>",
            "exec",
            ast.PyCF_ONLY_AST,
            dont_inherit=True,
            optimize=0,
        )
    except SyntaxError:
        return None
    if isinstance(tree, ast.Module) and tree.body:
        node = tree.body[0]
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            return ast.get_docstring(node, clean=False)
    return None


def write_exception_docs(module: ModuleType) -> Path:
    """Write action descriptions and exception data next to the module for inclusion in its wheel."""
    fingerprints = code_fingerprints(module)
    entries: dict[str, list[list[str | int]]] = {}
    descriptions: dict[str, str] = {}
    for function in module_functions(module):
        if (source := function_source(function)) is None:
            continue
        if (description := source_description(source)) is not None:
            descriptions[function.__qualname__] = description
        rows = [
            [error.__module__, error.__qualname__, *sorted(statuses)]
            for error, statuses in source_exception_cases(function, source)
        ]
        if rows:
            entries[function.__qualname__] = rows
    path = documentation_file(module, "rest")
    path.write_text(
        json.dumps(
            {
                "module": module.__name__,
                "code": fingerprints,
                "functions": entries,
                "descriptions": descriptions,
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return path
