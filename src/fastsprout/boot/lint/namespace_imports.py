"""Find module declarations re-exported from the same package."""

from collections.abc import Iterator
from pathlib import Path

import astroid.nodes as nodes
from astroid.exceptions import AstroidError
from astroid.util import safe_infer

__all__ = ["attribute_calls", "imported_calls", "same_project"]


def attribute_calls(
    module: nodes.Module, value: nodes.NodeNG
) -> Iterator[nodes.Call]:
    if (
        isinstance(value, nodes.Attribute)
        and isinstance(imported := safe_infer(value.expr), nodes.Module)
        and same_project(module, imported)
    ):
        yield from imported_bindings(imported, [(value.attrname, None)], set())


def same_project(module: nodes.Module, imported: nodes.Module) -> bool:
    if not isinstance(module.file, str) or not isinstance(imported.file, str):
        return False
    root = project_root(Path(module.file).resolve().parent)
    source = Path(imported.file).resolve()
    if not source.is_relative_to(root):
        return False
    directory = source.parent
    while directory != root:
        if (directory / "pyproject.toml").is_file():
            return False
        directory = directory.parent
    return True


def project_root(directory: Path) -> Path:
    while (
        not (directory / "pyproject.toml").is_file()
        and (directory.parent / "__init__.py").is_file()
    ):
        directory = directory.parent
    return directory


def imported_calls(module: nodes.Module) -> Iterator[nodes.Call]:
    seen: set[tuple[nodes.Module, str]] = set()
    for statement in module.body:
        if isinstance(statement, nodes.ImportFrom) and (
            imported := local_import(module, statement)
        ):
            yield from imported_bindings(imported, statement.names, seen)


def local_import(
    module: nodes.Module, statement: nodes.ImportFrom
) -> nodes.Module | None:
    prefix = module.name if module.package else module.name.rpartition(".")[0]
    name = statement.modname or ""
    if not statement.level and not (
        prefix and (name == prefix or name.startswith(f"{prefix}."))
    ):
        return None
    try:
        imported = statement.do_import_module()
    except AstroidError:
        return None
    return imported if same_project(module, imported) else None


def imported_bindings(
    module: nodes.Module,
    names: list[tuple[str, str | None]],
    seen: set[tuple[nodes.Module, str]],
) -> Iterator[nodes.Call]:
    for name, _ in names:
        key = (module, name)
        if key in seen:
            continue
        seen.add(key)
        for binding in module.locals.get(name, ()):
            yield from binding_calls(module, binding, name, seen)


def binding_calls(
    module: nodes.Module,
    binding: object,
    name: str,
    seen: set[tuple[nodes.Module, str]],
) -> Iterator[nodes.Call]:
    if (
        isinstance(binding, nodes.AssignName)
        and isinstance(binding.parent, nodes.Assign | nodes.AnnAssign)
        and isinstance(binding.parent.value, nodes.Call)
    ):
        yield binding.parent.value
    elif isinstance(binding, nodes.ImportFrom) and (
        imported := local_import(module, binding)
    ):
        for original, alias in binding.names:
            if (alias or original) == name:
                yield from imported_bindings(imported, [(original, None)], seen)
