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
from .openapi import openapi_service
from .project import Layer, ModuleDependency
from .protobuf import protobuf_service
from .service import ServiceSource, module_files

__all__ = ["generate_module", "generate_service", "lock_project"]


def generate_module(
    package: str,
    destination: Path,
    *,
    openapi: Path | None = None,
    proto: Path | None = None,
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
    service = read_contract(package, openapi, proto)
    data = module_context(
        package,
        distribution,
        destination,
        docs=docs,
        interface=service.interface if service else None,
        standalone=standalone,
        fastsprout_source=fastsprout_source,
        python=python,
        layers=layers,
        modules=modules,
        dependencies=dependencies,
        runtime_dependencies=runtime_dependencies,
    )
    render_project(package, destination, data, service)
    if lock:
        lock_project(destination)
    if git:
        initialize_repository(destination)
    return destination


def render_project(
    package: str,
    destination: Path,
    data: dict[str, TemplateValue],
    service: ServiceSource | None,
) -> None:
    generated: dict[str, str] = {}
    if service is not None:
        if data["standalone"] or not data["has_actions"]:
            raise FastSproutError(
                "Contract imports require actions and their own boot mode"
            )
        generated = module_files(service, package, str(data["class_name"]))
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
    write_sources(destination, generated)
    format_project(destination / "src", generated=bool(generated))


def write_sources(destination: Path, generated: dict[str, str]) -> None:
    for filename, code in generated.items():
        target = destination / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code, encoding="utf-8")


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
                str(destination),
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


def read_contract(
    package: str, openapi: Path | None, proto: Path | None
) -> ServiceSource | None:
    if openapi is not None and proto is not None:
        raise FastSproutError("Choose either --proto or --openapi")
    if proto is not None:
        return protobuf_service(proto)
    if openapi is not None:
        return openapi_service(
            openapi, "".join(part.capitalize() for part in package.split("_"))
        )
    return None


def generate_service(source: Path, destination: Path) -> None:
    validate_names(destination.name, destination.name)
    if destination.exists() or destination.is_symlink():
        raise FastSproutError(f"Destination already exists: {destination}")
    service = read_contract(
        destination.name,
        source if source.suffix == ".json" else None,
        source if source.suffix == ".proto" else None,
    )
    if service is None:
        raise FastSproutError("Expected a .proto or .json contract")
    destination.mkdir(parents=True)
    write_sources(destination, service.files())
    format_project(destination, generated=True)
