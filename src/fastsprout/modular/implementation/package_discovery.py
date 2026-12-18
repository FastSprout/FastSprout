"""Find loaded Python modules owned by an installed distribution."""

from importlib.metadata import Distribution
from inspect import getattr_static
from pathlib import Path
from sys import modules
from types import ModuleType
from typing import cast

from pydantic_settings import BaseSettings

from ..protocols import Facadeable, Moduleable

__all__ = ["module_facades", "package_namespaces"]


def package_namespaces(
    namespace: ModuleType, distribution: Distribution | None
) -> tuple[ModuleType, ...]:
    if distribution is None or distribution.files is None:
        return (namespace,)
    paths = {
        Path(str(distribution.locate_file(file))).resolve()
        for file in distribution.files
        if file.suffix == ".py"
    }
    if not paths:
        return (namespace,)
    found: dict[str, ModuleType] = {}
    for candidate in tuple(modules.values()):
        if (
            isinstance(candidate, ModuleType)
            and isinstance((filename := vars(candidate).get("__file__")), str)
            and Path(filename).resolve() in paths
        ):
            found[candidate.__name__] = candidate
    return tuple(found[name] for name in sorted(found))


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
