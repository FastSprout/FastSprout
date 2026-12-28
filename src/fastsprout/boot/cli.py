"""FastSprout's boot command line interface."""

import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Annotated

import typer
from packaging.utils import canonicalize_name

from fastsprout.core import FastSproutError, ValidationError
from fastsprout.interfaces.cli.declaration import arguments

from .implementation import Boot
from .implementation.documentation_files import (
    check_directories,
    check_files,
    write_documentation,
)
from .implementation.project_inspection import inspect_project
from .implementation.project_skill import write_skill
from .scaffold import Layer, ModuleDependency, generate_module
from .server import start_workers, worker_group
from .startup import StartupSettings, current_startup, select_mode

__all__ = ["boot", "launch", "new"]

boot: typer.Typer = typer.Typer(
    name="fastsprout", no_args_is_help=True, add_completion=False
)
boot_commands: typer.Typer = typer.Typer(
    no_args_is_help=True, help="Bootstrap and project tools."
)
modular_commands: typer.Typer = typer.Typer(
    help="Modular layer: typed module facades."
)
boot.add_typer(boot_commands, name="boot")
boot.add_typer(modular_commands, name="modular")


class CommandArgumentError(typer.BadParameter, FastSproutError):
    """Show a framework validation error as a Typer usage error."""


@boot_commands.command("settings")
def export_settings(
    application: Annotated[
        str | None, typer.Option(help="Python declaration as module:attribute")
    ] = None,
    mode: Annotated[str | None, typer.Option(help="Execution mode")] = None,
) -> None:
    """Generate configuration references for the selected modules."""
    settings = export_startup(application, mode)
    try:
        write_settings(settings, Path.cwd())
    except FastSproutError as error:
        raise CommandArgumentError(str(error)) from error


def export_startup(
    application: str | None, mode: str | None
) -> StartupSettings:
    options: dict[str, str] = {}
    if application is not None:
        options["application"] = application
    if mode is not None:
        options["mode"] = mode
    try:
        return StartupSettings(**options)
    except ValidationError as error:
        raise CommandArgumentError(str(error)) from error


@boot_commands.command("docs")
def export_docs(
    application: Annotated[
        str | None, typer.Option(help="Python declaration as module:attribute")
    ] = None,
    mode: Annotated[str | None, typer.Option(help="Execution mode")] = None,
    services: Annotated[
        bool,
        typer.Option(
            "--services/--no-services", help="Include service references"
        ),
    ] = True,
    graph: Annotated[
        bool, typer.Option("--graph", help="Include a dependency diagram")
    ] = False,
) -> None:
    """Generate public module API references."""
    settings = export_startup(application, mode)
    try:
        project = Path.cwd()
        result = inspect_project(settings, project, "docs", services, graph)
        write_documentation(project, result)
        write_skill(project)
    except FastSproutError as error:
        raise CommandArgumentError(str(error)) from error


@boot_commands.command("graph")
def export_graph(
    application: Annotated[
        str | None, typer.Option(help="Python declaration as module:attribute")
    ] = None,
    mode: Annotated[str | None, typer.Option(help="Execution mode")] = None,
) -> None:
    """Print declared dependencies and observed imports as Graphviz DOT."""
    settings = export_startup(application, mode)
    try:
        result = inspect_project(settings, Path.cwd(), "graph", True)
        if not isinstance(result, str):
            raise FastSproutError("Invalid module graph output")
        typer.echo(result, nl=False)
    except FastSproutError as error:
        raise CommandArgumentError(str(error)) from error


def write_settings(settings: StartupSettings, project: Path) -> None:
    """Write configuration references from the isolated exporter."""
    values = inspect_project(settings, project, "settings", True)
    if (
        not isinstance(values, list)
        or len(values) != 2
        or not all(isinstance(value, str) for value in values)
    ):
        raise FastSproutError("Invalid settings export output")
    dotenv, reference = values
    generated = project / "docs" / "generated"
    check_directories(generated.parent, generated)
    check_files(project / ".env.example", generated / "configuration.md")
    (project / ".env.example").write_text(dotenv, encoding="utf-8")
    generated.mkdir(parents=True, exist_ok=True)
    (generated / "configuration.md").write_text(reference, encoding="utf-8")


def launch(application: Boot) -> None:
    """Run a console entry point and report invalid input after shutdown."""
    startup = current_startup.get()
    group = worker_group(application)
    if startup is not None and group is not None:
        start_workers(group, startup, shared=len(application.adapters) > 1)
        return
    application.launch()


@boot_commands.command()
def run(
    command: Annotated[
        list[str] | None, typer.Argument(help="Application command after --")
    ] = None,
    application: Annotated[
        str | None, typer.Option(help="Python declaration as module:attribute")
    ] = None,
    mode: Annotated[str | None, typer.Option(help="Execution mode")] = None,
) -> None:
    """Start a project's configured execution mode."""
    search_path = str(Path.cwd())
    sys.path.insert(0, search_path)
    try:
        settings = export_startup(application, mode)
        try:
            selected = select_mode(settings)
        except (FastSproutError, ValidationError) as error:
            raise CommandArgumentError(str(error)) from error
        token = current_startup.set(settings)
        cli_token = arguments.set(tuple(command or ()))
        try:
            launch(selected)
        finally:
            arguments.reset(cli_token)
            current_startup.reset(token)
    finally:
        for index, path in enumerate(sys.path):
            if path is search_path:
                del sys.path[index]
                break


@boot_commands.command()
def new(
    package: Annotated[str, typer.Argument(help="Python import package name")],
    destination: Annotated[
        Path | None, typer.Option(help="Destination for the new module project")
    ] = None,
    distribution: Annotated[
        str | None, typer.Option(help="Distribution name on the package index")
    ] = None,
    docs: Annotated[
        bool, typer.Option("--docs", help="Include optional docs tooling")
    ] = False,
    standalone: Annotated[
        bool, typer.Option("--standalone", help="Add a CLI and TUI command")
    ] = False,
    fastsprout_source: Annotated[
        Path | None, typer.Option(help="Use a local FastSprout checkout")
    ] = None,
    python: Annotated[
        str | None,
        typer.Option(
            "--python", help="Python minor (3.13) or requires-python range"
        ),
    ] = None,
    layer: Annotated[
        list[Layer] | None,
        typer.Option(
            "--layer", help="FastSprout layers; repeat for multiple layers"
        ),
    ] = None,
    module: Annotated[
        list[str] | None,
        typer.Option(
            "--module",
            help="Public facade and PEP 508 requirement: orders.facade:OrdersFacade=acme-orders>=1,<2",
        ),
    ] = None,
    module_source: Annotated[
        list[str] | None,
        typer.Option(
            "--module-source", help="Local module override: distribution=path"
        ),
    ] = None,
    dependency: Annotated[
        list[str] | None,
        typer.Option(
            "--dependency", help="Additional base package requirement"
        ),
    ] = None,
    runtime_dependency: Annotated[
        list[str] | None,
        typer.Option(
            "--runtime-dependency",
            help="Implementation-only package requirement",
        ),
    ] = None,
    lock: Annotated[
        bool,
        typer.Option(
            "--lock/--no-lock", help="Resolve dependencies and write uv.lock"
        ),
    ] = True,
    git: Annotated[
        bool,
        typer.Option(
            "--git/--no-git",
            help="Initialize Git and install hooks automatically",
        ),
    ] = True,
) -> None:
    """Generate a module project."""
    try:
        project = generate_module(
            package,
            destination or Path(package),
            distribution=distribution,
            docs=docs,
            standalone=standalone,
            fastsprout_source=fastsprout_source,
            python=python,
            layers=layer if layer is not None else (Layer.CORE, Layer.ACTIONS),
            modules=parse_modules(module or (), module_source or ()),
            dependencies=dependency or (),
            runtime_dependencies=runtime_dependency or (),
            lock=lock,
            git=git,
        )
    except (FastSproutError, ValueError, OSError) as error:
        raise CommandArgumentError(str(error)) from error
    typer.echo(f"Created {project}")


def parse_modules(
    values: Sequence[str], sources: Sequence[str]
) -> tuple[ModuleDependency, ...]:
    modules = {
        module.distribution: module
        for module in (ModuleDependency.parse(value) for value in values)
    }
    if len(modules) != len(values):
        raise FastSproutError(
            "Each module distribution may be declared only once"
        )
    for value in sources:
        name, separator, path = value.partition("=")
        name = canonicalize_name(name)
        if not separator or name not in modules:
            raise FastSproutError(
                "Module source must use a declared distribution=path"
            )
        modules[name] = replace(modules[name], source=Path(path))
    return tuple(modules.values())


@modular_commands.callback(invoke_without_command=True)
def show_modular_help(context: typer.Context) -> None:
    """Show the modular layer's available commands."""
    if context.invoked_subcommand is None:
        typer.echo(context.get_help())
