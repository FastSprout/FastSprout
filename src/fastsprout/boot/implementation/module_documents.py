"""Read authored module guides from installed distributions."""

from base64 import b64encode
from collections.abc import Sequence
from importlib import import_module
from importlib.metadata import Distribution
from pathlib import Path, PurePath

from packaging.utils import InvalidName, canonicalize_name

from fastsprout.core import FastSproutError
from fastsprout.modular import Facadeable
from fastsprout.modular.implementation.package_discovery import (
    namespace_distribution,
)

from .discovery import ModuleGraph
from .inspection import module_selection
from .runtime import Boot

__all__ = ["distribution_documents", "module_documents"]


def documentation_prefix(
    files: Sequence[PurePath], package: str
) -> tuple[str, ...] | None:
    parts = package.split(".")
    for depth in range(len(parts), 0, -1):
        prefix = (*parts[:depth], "docs")
        if any(file.parts[: len(prefix)] == prefix for file in files):
            return prefix
    return None


def distribution_name(distribution: Distribution) -> str:
    try:
        return canonicalize_name(distribution.name, validate=True)
    except (TypeError, InvalidName) as error:
        raise FastSproutError("Invalid module distribution name") from error


def distribution_documents(
    distribution: Distribution, package: str
) -> dict[str, str]:
    owner = distribution_name(distribution)
    files = distribution.files or ()
    prefix = documentation_prefix(files, package)
    if prefix is None:
        return {}
    root = Path(str(distribution.locate_file(Path(*prefix)))).resolve()
    found: dict[str, str] = {}
    for file in files:
        parts = file.parts
        if (
            parts[: len(prefix)] != prefix
            or len(parts) <= len(prefix)
            or ".." in parts
        ):
            continue
        source = Path(str(distribution.locate_file(file))).resolve()
        if not source.is_relative_to(root) or not source.is_file():
            raise FastSproutError(f"Invalid documentation file: {file}")
        name = "/".join((owner, *parts[len(prefix) :]))
        found[name] = b64encode(source.read_bytes()).decode("ascii")
    return found


def facade_documents(
    graph: ModuleGraph, facade: type[Facadeable]
) -> dict[str, str]:
    owner = graph.owner(facade)
    if owner is None:
        return {}
    package = graph.selected_package(owner)
    return distribution_documents(
        package.distribution, package.contract.module
    ) or distribution_documents(package.distribution, facade.__module__)


def module_documents(boot: Boot) -> dict[str, str]:
    """Return packaged guides without starting modules."""
    graph, namespaces = module_selection(boot)
    found: dict[str, str] = {}
    for module in graph.order():
        found.update(facade_documents(graph, module.facade))
    for name in namespaces:
        # pylint: disable-next=lazy-import
        namespace = import_module(name)
        if distribution := namespace_distribution(namespace):
            found.update(distribution_documents(distribution, name))
    return found
