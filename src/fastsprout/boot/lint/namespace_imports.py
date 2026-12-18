"""Find module declarations re-exported from the same package."""

from collections.abc import Iterator
from pathlib import Path

import astroid.nodes as nodes
from astroid.exceptions import AstroidError

__all__ = ["imported_calls", "same_project"]


def same_project(module: nodes.Module, imported: nodes.Module) -> bool:
    if not isinstance(module.file, str) or not isinstance(imported.file, str):
        return False
    root = Path(module.file).resolve().parent
    source = Path(imported.file).resolve()
    if not source.is_relative_to(root):
        return False
    directory = source.parent
    while directory != root:
        if (directory / "pyproject.toml").is_file():
            return False
        directory = directory.parent
    return True


def imported_calls(module: nodes.Module) -> Iterator[nodes.Call]:
    for statement in module.body:
        if isinstance(statement, nodes.ImportFrom) and (
            imported := local_import(module, statement)
        ):
            yield from imported_bindings(imported, statement.names)


def local_import(
    module: nodes.Module, statement: nodes.ImportFrom
) -> nodes.Module | None:
    prefix = module.name if module.package else module.name.rpartition(".")[0]
    if not statement.level and not (
        prefix and (statement.modname or "").startswith(f"{prefix}.")
    ):
        return None
    try:
        imported = statement.do_import_module()
    except AstroidError:
        return None
    return imported if same_project(module, imported) else None


def imported_bindings(
    module: nodes.Module, names: list[tuple[str, str | None]]
) -> Iterator[nodes.Call]:
    for name, _ in names:
        for binding in module.locals.get(name, ()):
            if (
                isinstance(binding, nodes.AssignName)
                and isinstance(binding.parent, nodes.Assign | nodes.AnnAssign)
                and isinstance(binding.parent.value, nodes.Call)
            ):
                yield binding.parent.value
