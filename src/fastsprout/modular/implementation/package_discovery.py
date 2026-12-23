"""Find loaded Python modules owned by an installed distribution."""

from collections.abc import Iterable, Iterator
from functools import partial
from importlib.metadata import (
    Distribution,
    distributions,
    packages_distributions,
)
from inspect import getattr_static
from json import loads
from pathlib import Path
from sys import modules
from types import ModuleType
from typing import cast
from urllib.parse import urlsplit
from urllib.request import url2pathname

from pydantic_settings import BaseSettings

from fastsprout.actions.action.group_ownership import action_sources
from fastsprout.core import FastSproutError

from ..protocols import Facadeable, Moduleable
from .ownership import namespace_conflict

__all__ = [
    "declared_action_sources",
    "loaded_children",
    "module_facades",
    "namespace_conflict",
    "namespace_distribution",
    "owned_namespaces",
    "package_namespaces",
]


def declared_action_sources(value: object) -> Iterator[object]:
    for source in action_sources(value):
        yield source
        if isinstance(source, partial):
            return


def loaded_children(namespace: ModuleType) -> tuple[ModuleType, ...]:
    paths = vars(namespace).get("__path__")
    if not isinstance(paths, Iterable):
        return ()
    roots = tuple(
        Path(path).resolve() for path in paths if isinstance(path, str)
    )
    children = []
    for candidate in tuple(modules.values()):
        if (
            isinstance(candidate, ModuleType)
            and candidate.__name__.startswith(f"{namespace.__name__}.")
            and isinstance((filename := vars(candidate).get("__file__")), str)
            and any(
                Path(filename).resolve().is_relative_to(root) for root in roots
            )
        ):
            children.append(candidate)
    return tuple(sorted(children, key=lambda child: child.__name__))


def owned_namespaces(
    declarations: dict[ModuleType, set[type[Facadeable]]],
    facades: set[type[Facadeable]],
    facade: type[Facadeable],
) -> Iterator[tuple[ModuleType, bool]]:
    for namespace, declared in declarations.items():
        local = {
            candidate
            for candidate in facades
            if candidate.__module__ == namespace.__name__
        }
        local.update(declared)
        candidates = local or facades
        if facade in candidates:
            yield namespace, len(candidates) > 1


def owns_source(candidate: Distribution, path: Path) -> bool:
    try:
        return any(
            Path(str(candidate.locate_file(file))).resolve() == path
            for file in candidate.files or ()
        )
    except UnicodeDecodeError:
        return False


def owns_editable_source(candidate: Distribution, path: Path) -> bool:
    try:
        root = editable_root(candidate)
    except FastSproutError:
        return False
    return root is not None and path.is_relative_to(root)


def indexed_distributions(
    name: str, candidates: tuple[Distribution, ...]
) -> tuple[Distribution, ...]:
    try:
        indexed = packages_distributions().get(name, ())
        return tuple(
            candidate for candidate in candidates if candidate.name in indexed
        )
    except UnicodeDecodeError:
        return candidates


def namespace_distribution(namespace: ModuleType) -> Distribution | None:
    filename = vars(namespace).get("__file__")
    if not isinstance(filename, str):
        return namespace_package_distribution(namespace)
    path = Path(filename).resolve()
    candidates = tuple(distributions())
    spec = namespace.__spec__
    name = (
        spec.name
        if namespace.__name__ == "__main__" and spec is not None
        else namespace.__name__
    )
    matches = [
        candidate
        for candidate in indexed_distributions(
            name.partition(".")[0], candidates
        )
        if owns_source(candidate, path)
    ]
    if not matches:
        matches = [
            candidate
            for candidate in candidates
            if owns_editable_source(candidate, path)
        ]
    if len(matches) > 1:
        raise FastSproutError(
            f"Ambiguous distribution for {namespace.__name__}"
        )
    return matches[0] if matches else None


def namespace_package_distribution(
    namespace: ModuleType,
) -> Distribution | None:
    paths = vars(namespace).get("__path__")
    if not isinstance(paths, Iterable):
        return None
    roots = tuple(
        Path(path).resolve() for path in paths if isinstance(path, str)
    )
    matches = [
        candidate
        for candidate in distributions()
        if owns_namespace(candidate, roots)
    ]
    if len(matches) > 1 or (
        matches
        and len(roots) > 1
        and not all(owns_namespace(matches[0], (root,)) for root in roots)
    ):
        raise FastSproutError(
            f"Ambiguous distribution for {namespace.__name__}"
        )
    return matches[0] if matches else None


def owns_namespace(candidate: Distribution, roots: tuple[Path, ...]) -> bool:
    try:
        return any(
            Path(str(candidate.locate_file(file)))
            .resolve()
            .is_relative_to(root)
            for file in candidate.files or ()
            for root in roots
            if root.name in file.parts
        ) or any(owns_editable_source(candidate, root) for root in roots)
    except UnicodeDecodeError:
        return False


def editable_root(distribution: Distribution) -> Path | None:
    try:
        value = distribution.read_text("direct_url.json")
        metadata: object = loads(value) if value else None
    except ValueError as error:
        raise FastSproutError(
            "Invalid editable distribution metadata"
        ) from error
    if not isinstance(metadata, dict):
        return None
    info: object = metadata.get("dir_info")
    if not isinstance(info, dict) or info.get("editable") is not True:
        return None
    return editable_path(metadata.get("url"))


def editable_path(url: object) -> Path:
    try:
        parsed = urlsplit(url) if isinstance(url, str) else None
    except ValueError as error:
        raise FastSproutError(
            "Invalid editable distribution metadata"
        ) from error
    if (
        parsed is None
        or parsed.scheme != "file"
        or parsed.netloc
        not in (
            "",
            "localhost",
        )
    ):
        raise FastSproutError("Invalid editable distribution metadata")
    return Path(url2pathname(parsed.path)).resolve()


def editable_prefix(
    namespace: ModuleType,
    distribution: Distribution,
    facade: type[Facadeable] | None,
) -> str:
    if facade is not None:
        for entry in distribution.entry_points:
            value: object = modules.get(entry.module)
            for name in (entry.attr or "").split("."):
                value = getattr_static(value, name, None)
            if value is facade:
                return entry.module.rpartition(".")[0] or entry.module
    return namespace.__name__.rpartition(".")[0] or namespace.__name__


def editable_namespaces(prefix: str, root: Path) -> tuple[ModuleType, ...]:
    found = {}
    for candidate in tuple(modules.values()):
        if (
            isinstance(candidate, ModuleType)
            and (
                candidate.__name__ == prefix
                or candidate.__name__.startswith(f"{prefix}.")
            )
            and isinstance((filename := vars(candidate).get("__file__")), str)
            and Path(filename).resolve().is_relative_to(root)
        ):
            found[candidate.__name__] = candidate
    return tuple(found[name] for name in sorted(found))


def installed_namespaces(paths: set[Path]) -> tuple[ModuleType, ...]:
    found: dict[str, ModuleType] = {}
    for candidate in tuple(modules.values()):
        if (
            isinstance(candidate, ModuleType)
            and isinstance((filename := vars(candidate).get("__file__")), str)
            and Path(filename).resolve() in paths
        ):
            found[candidate.__name__] = candidate
    return tuple(found[name] for name in sorted(found))


def package_namespaces(
    namespace: ModuleType,
    distribution: Distribution | None,
    facade: type[Facadeable] | None = None,
) -> tuple[ModuleType, ...]:
    if distribution is None:
        return (namespace,)
    root = editable_root(distribution)
    if root is not None:
        return editable_namespaces(
            editable_prefix(namespace, distribution, facade), root
        )
    paths = {
        Path(str(distribution.locate_file(file))).resolve()
        for file in distribution.files or ()
        if file.suffix == ".py"
    }
    if not paths:
        return (namespace,)
    return installed_namespaces(paths)


def module_facades(
    namespace: ModuleType, owners: set[str]
) -> set[type[Facadeable]]:
    facades: set[type[Facadeable]] = set()
    missing = object()
    for value in vars(namespace).values():
        if not all(
            getattr_static(value, name, missing) is not missing
            for name in ("facade", "settings", "configure", "__help__")
        ):
            continue
        candidate = cast(Moduleable[Facadeable, BaseSettings], value).facade
        if isinstance(candidate, type) and candidate.__module__ in owners:
            facades.add(candidate)
    return facades
