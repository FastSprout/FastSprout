"""Create independently installable modules from the bundled Copier template."""

import keyword
import subprocess
import sys
from collections.abc import Sequence
from importlib.resources import as_file, files
from pathlib import Path

import copier
from packaging.utils import canonicalize_name

from fastsprout.core import FastSproutError

from .context import TemplateValue, module_context
from .git import initialize_repository
from .openapi import openapi_files
from .project import Layer, ModuleDependency

__all__ = ["generate_module", "lock_project"]


def generate_module(
    package: str,
    destination: Path,
    *,
    openapi: Path | None = None,
    distribution: str | None = None,
    docs: bool = False,
    standalone: bool = False,
    fastsprout_source: Path | None = None,
    python: str | None = None,
    layers: Sequence[Layer] = (Layer.CORE, Layer.ACTIONS),
    modules: Sequence[ModuleDependency] = (),
    dependencies: Sequence[str] = (),
    runtime_dependencies: Sequence[str] = (),
    lock: bool = True,
    git: bool = True,
) -> Path:
    """Generate a new module without modifying an existing destination."""
    distribution = (
        distribution if distribution is not None else package.replace("_", "-")
    )
    validate_names(package, distribution)
    destination = destination.parent.resolve() / destination.name
    if destination.exists() or destination.is_symlink():
        raise FastSproutError(f"Destination already exists: {destination}")
    if (
        fastsprout_source is not None
        and not (fastsprout_source / "pyproject.toml").is_file()
    ):
        raise FastSproutError(
            "The FastSprout source must contain pyproject.toml"
        )
    data = module_context(
        package,
        distribution,
        destination,
        docs=docs,
        rest=openapi is not None,
        standalone=standalone,
        fastsprout_source=fastsprout_source,
        python=python,
        layers=layers,
        modules=modules,
        dependencies=dependencies,
        runtime_dependencies=runtime_dependencies,
    )
    render_project(package, destination, data, openapi)
    if lock:
        lock_project(destination)
    if git:
        initialize_repository(destination)
    return destination


def render_project(
    package: str,
    destination: Path,
    data: dict[str, TemplateValue],
    openapi: Path | None,
) -> None:
    generated: dict[str, str] = {}
    if openapi is not None:
        if data["standalone"] or not data["has_actions"]:
            raise FastSproutError(
                "OpenAPI requires actions and a REST boot mode"
            )
        generated = openapi_files(openapi, package, str(data["class_name"]))
    destination.mkdir(parents=True)
    with as_file(
        files("fastsprout.boot.scaffold").joinpath("templates", "module")
    ) as template:
        copier.run_copy(
            str(template),
            destination,
            data=data,
            exclude=["src", "README.md"] if generated else [],
            defaults=True,
            overwrite=False,
            quiet=True,
        )
    for filename, code in generated.items():
        target = destination / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code, encoding="utf-8")
    format_project(destination, generated=bool(generated))


def format_project(destination: Path, *, generated: bool = False) -> None:
    """Use the project's standard formatter for variable-length names and imports."""
    for arguments in (
        (
            "check",
            "--fix",
            "--select",
            "I,RUF022,F401" if generated else "I,RUF022",
        ),
        ("format",),
    ):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                *arguments,
                str(destination / "src"),
            ],
            check=True,
            capture_output=True,
            text=True,
        )


def lock_project(destination: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "uv", "lock", "--project", str(destination)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise FastSproutError(
            f"Cannot resolve module dependencies; project kept at {destination}:\n{result.stderr}"
        )


def validate_names(package: str, distribution: str) -> None:
    if not package.isidentifier() or keyword.iskeyword(package):
        raise FastSproutError(
            "The package name must be a valid Python identifier"
        )
    if package in {"fastsprout", "tests"}:
        raise FastSproutError(
            "The package name conflicts with framework or test imports"
        )
    if package.startswith("_"):
        raise FastSproutError("The package name must be public")
    if canonicalize_name(distribution, validate=True) == "fastsprout":
        raise FastSproutError("The distribution name conflicts with FastSprout")
