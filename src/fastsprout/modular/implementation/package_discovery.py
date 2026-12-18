"""Find loaded Python modules owned by an installed distribution."""

from importlib.metadata import Distribution
from inspect import getattr_static
from json import loads
from pathlib import Path
from sys import modules
from types import ModuleType
from typing import cast
from urllib.parse import urlsplit
from urllib.request import url2pathname

from pydantic_settings import BaseSettings

from fastsprout.core import FastSproutError

from ..protocols import Facadeable, Moduleable

__all__ = ["module_facades", "package_namespaces"]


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
