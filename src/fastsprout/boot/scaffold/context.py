"""Prepare one consistent module specification for every project template."""

import os
from collections.abc import Sequence
from pathlib import Path

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

from fastsprout.core import FastSproutError

from .metadata import PackageMetadata
from .project import Layer, ModuleDependency, resolve_layers
from .python import FrameworkMetadata, PythonTarget

__all__ = ["TemplateValue", "module_context", "source_path"]

type TemplateValue = str | bool | list[str] | list[dict[str, str]]


def source_path(source: Path, destination: Path) -> str:
    try:
        return Path(
            os.path.relpath(source.resolve(), destination.resolve())
        ).as_posix()
    except ValueError:
        return source.resolve().as_posix()


def module_source_path(
    source: Path, destination: Path, target: PythonTarget
) -> str:
    metadata = PackageMetadata.load(source)
    project_python = SpecifierSet(target.requires_python)
    # Minor wildcards should not imply support for prereleases.
    prereleases = bool(project_python.prereleases)
    project_python.prereleases = prereleases
    source_python = SpecifierSet(
        metadata.requires_python, prereleases=prereleases
    )
    if not project_python.is_subset(source_python):
        raise FastSproutError(
            f"Local module {metadata.name} requires Python "
            f"{metadata.requires_python}, incompatible with the project "
            f"range {target.requires_python}"
        )
    return source_path(source, destination)


def module_context(
    package: str,
    distribution: str,
    destination: Path,
    *,
    docs: bool,
    standalone: bool = False,
    interface: str | None = None,
    fastsprout_source: Path | None,
    python: str | None,
    layers: Sequence[Layer],
    modules: Sequence[ModuleDependency],
    dependencies: Sequence[str],
    runtime_dependencies: Sequence[str],
) -> dict[str, TemplateValue]:
    framework = FrameworkMetadata.load(fastsprout_source)
    target = PythonTarget.resolve(python, framework)
    selected = resolve_layers(
        (*layers, Layer.ACTIONS) if standalone else layers
    )
    module_values = dependency_context(package, distribution, modules)
    bound = f">={framework.version},<{Version(framework.version).major + 1}"
    extras = [
        layer.value
        for layer in selected
        if layer is not Layer.MODULAR and layer.value in framework.extras
    ]
    runtime = [str(Requirement(value)) for value in runtime_dependencies]
    if interface:
        extras.append(interface)
    if extras:
        runtime.append(f"fastsprout[{','.join(extras)}]{bound}")
    sources = [
        {
            "name": module.distribution,
            "path": module_source_path(module.source, destination, target),
        }
        for module in modules
        if module.source is not None
    ]
    if fastsprout_source is not None:
        sources.insert(
            0,
            {
                "name": "fastsprout",
                "path": source_path(fastsprout_source, destination),
            },
        )
    return {
        "package_name": package,
        "distribution_name": distribution,
        "class_name": "".join(part.capitalize() for part in package.split("_")),
        "fastsprout_bound": bound,
        "requires_python": target.requires_python,
        "python_versions": list(target.versions),
        "python_default": target.default,
        "layers": [layer.value for layer in selected],
        "has_actions": Layer.ACTIONS in selected,
        "has_data": Layer.DATA in selected,
        "has_sql": Layer.DATA_SQL in selected,
        "has_events": Layer.EVENTS in selected,
        "dependencies": [
            f"fastsprout[modular]{bound}",
            *(str(Requirement(value)) for value in dependencies),
            *(str(Requirement(module.requirement)) for module in modules),
        ],
        "runtime_dependencies": runtime,
        "modules": module_values,
        "sources": sources,
        "docs": docs,
        "standalone": standalone,
    }


def dependency_context(
    package: str, distribution: str, modules: Sequence[ModuleDependency]
) -> list[dict[str, str]]:
    names = {"settings"}
    distributions: set[str] = {canonicalize_name(distribution)}
    result: list[dict[str, str]] = []
    for module in modules:
        if (
            module.field in names
            or module.distribution in distributions
            or module.package == package
        ):
            raise FastSproutError(
                f"Duplicate, reserved or self module dependency: {module.facade}"
            )
        names.add(module.field)
        distributions.add(module.distribution)
        result.append(
            {
                "package": module.package,
                "facade_module": module.package + ".facade",
                "symbol": module.symbol,
                "field": module.field,
                "import_alias": module.field + "_facade",
                "requirement": str(Requirement(module.requirement)),
                "distribution": module.distribution,
                "target": module.facade,
            }
        )
    return result
