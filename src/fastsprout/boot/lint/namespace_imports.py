"""Find module declarations re-exported from the same package."""

from collections.abc import Iterable, Iterator
from pathlib import Path

import astroid.nodes as nodes
from astroid.bases import Proxy
from astroid.exceptions import AstroidError
from astroid.manager import AstroidManager
from astroid.util import safe_infer

__all__ = [
    "attribute_calls",
    "declared_values",
    "import_sources",
    "imported_calls",
    "imported_submodules",
    "same_project",
]


def declared_values(module: nodes.Module) -> tuple[nodes.NodeNG, ...]:
    bindings: dict[str, nodes.NodeNG] = {}
    for statement in module.body:
        pairs: Iterable[
            tuple[nodes.NodeNG | Proxy, nodes.NodeNG | Proxy | None]
        ]
        if isinstance(statement, nodes.AnnAssign):
            pairs = ((statement.target, statement.value),)
        elif isinstance(statement, nodes.Assign):
            value = statement.value
            if (
                len(statement.targets) == 1
                and isinstance(statement.targets[0], nodes.Tuple | nodes.List)
                and isinstance(value, nodes.Tuple | nodes.List)
                and len(statement.targets[0].elts) == len(value.elts)
            ):
                pairs = zip(statement.targets[0].elts, value.elts, strict=True)
            else:
                pairs = ((target, value) for target in statement.targets)
        else:
            continue
        bindings.update(
            [
                (
                    target.name,
                    bindings.get(value.name, value)
                    if isinstance(value, nodes.Name)
                    else value,
                )
                for target, value in pairs
                if isinstance(target, nodes.AssignName)
                and isinstance(value, nodes.NodeNG)
            ]
        )
    return tuple(bindings.values())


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


def imported_submodules(module: nodes.Module) -> Iterator[nodes.Module]:
    for statement in module.body:
        if isinstance(statement, nodes.ImportFrom):
            yield from submodules_in_import(module, statement)
        elif isinstance(statement, nodes.Import):
            yield from absolute_submodules(module, statement)


def import_sources(
    module: nodes.Module,
) -> Iterator[tuple[nodes.NodeNG, nodes.Module]]:
    seen = {module.name}
    for statement in module.body:
        for source in sources_in_statement(module, statement):
            yield from transitive_sources(statement, source, seen)


def transitive_sources(
    statement: nodes.NodeNG, module: nodes.Module, seen: set[str]
) -> Iterator[tuple[nodes.NodeNG, nodes.Module]]:
    if module.name in seen:
        return
    seen.add(module.name)
    yield statement, module
    for child in module.body:
        for source in sources_in_statement(module, child):
            yield from transitive_sources(statement, source, seen)


def sources_in_statement(
    module: nodes.Module, statement: nodes.NodeNG
) -> Iterator[nodes.Module]:
    if isinstance(statement, nodes.ImportFrom):
        parent = local_import(module, statement)
        if parent is not None:
            yield parent
            for name, _ in statement.names:
                yield from reexport_origins(parent, name)
        yield from submodules_in_import(module, statement)
    elif isinstance(statement, nodes.Import):
        yield from absolute_submodules(module, statement)


def reexport_origins(module: nodes.Module, name: str) -> Iterator[nodes.Module]:
    seen: set[tuple[nodes.Module, str]] = set()
    while (module, name) not in seen:
        seen.add((module, name))
        origin = imported_origin(module, name)
        if origin is None:
            return
        module, name = origin
        yield module


def imported_origin(
    module: nodes.Module, name: str
) -> tuple[nodes.Module, str] | None:
    binding = next(reversed(module.locals.get(name, ())), None)
    if not isinstance(binding, nodes.ImportFrom):
        return None
    imported = local_import(module, binding)
    if imported is None:
        return None
    original = next(
        (
            source
            for source, alias in binding.names
            if (alias or source) == name
        ),
        name,
    )
    return imported, original


def absolute_submodules(
    module: nodes.Module, statement: nodes.Import
) -> Iterator[nodes.Module]:
    for name, _ in statement.names:
        if name.partition(".")[0] != module.name.partition(".")[0]:
            continue
        try:
            imported = AstroidManager().ast_from_module_name(name)
        except AstroidError:
            continue
        if same_project(module, imported):
            yield imported


def submodules_in_import(
    module: nodes.Module, statement: nodes.ImportFrom
) -> Iterator[nodes.Module]:
    imported = local_import(module, statement)
    if imported is None or not imported.package:
        return
    for name, _ in statement.names:
        child_name = submodule_name(imported, name)
        if child_name is None:
            continue
        child = resolve_submodule(imported, child_name)
        if child is not None and same_project(module, child):
            yield child


def submodule_name(package: nodes.Module, name: str) -> str | None:
    if name == "*":
        return None
    bindings = package.locals.get(name, ())
    if not bindings:
        return name
    binding = bindings[-1]
    if isinstance(binding, nodes.ImportFrom) and (
        binding.level == 1 and not binding.modname
    ):
        return next(
            (
                original
                for original, alias in binding.names
                if (alias or original) == name
            ),
            None,
        )
    return None


def resolve_submodule(package: nodes.Module, name: str) -> nodes.Module | None:
    try:
        return AstroidManager().ast_from_module_name(f"{package.name}.{name}")
    except AstroidError:
        return None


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
