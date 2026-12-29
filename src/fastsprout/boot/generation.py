"""Boot code generation commands and shared application selection."""

import asyncio
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer

import fastsprout.interfaces.grpc as grpc_interface
from fastsprout.core import FastSproutError, ValidationError

from .implementation.grpc import generate_grpc
from .scaffold.generator import generate_service
from .startup import StartupSettings, select_mode

__all__ = ["CommandArgumentError", "export_startup", "generate_commands"]

generate_commands: typer.Typer = typer.Typer(no_args_is_help=True)


class CommandArgumentError(typer.BadParameter, FastSproutError):
    """Show a framework validation error as a Typer usage error."""


@generate_commands.command("service")
def import_service(
    source: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    output: Path | None = None,
) -> None:
    """Create a service package from OpenAPI JSON or proto3 RPCs."""
    destination = output or Path("generated") / source.stem.replace("-", "_")
    try:
        generate_service(source, destination)
    except (
        FastSproutError,
        OSError,
        ValueError,
        subprocess.CalledProcessError,
    ) as error:
        raise CommandArgumentError(str(error)) from error
    typer.echo(f"Created {destination}")


@generate_commands.command("schema")
def import_schema(
    source: Annotated[
        Path, typer.Argument(exists=True, dir_okay=False, resolve_path=True)
    ],
    output: Path = Path("schemas.py"),
) -> None:
    """Generate FastSprout schemas from a proto3 file and its imports."""
    try:
        code = grpc_interface.generate_schemas(source)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as target:
            target.write(code)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--isolated",
                "--fix",
                "--select",
                "F401,I",
                str(output),
            ],
            check=True,
        )
        subprocess.run(
            [sys.executable, "-m", "ruff", "format", "--isolated", str(output)],
            check=True,
        )
    except ModuleNotFoundError as error:
        raise CommandArgumentError(
            "Install fastsprout[grpc] to import Protobuf"
        ) from error
    except (FastSproutError, OSError, subprocess.CalledProcessError) as error:
        raise CommandArgumentError(str(error)) from error


@generate_commands.command("grpc")
def export_grpc(
    application: str | None = None,
    mode: str | None = None,
    output: Path = Path("generated/grpc"),
    check: Annotated[
        bool,
        typer.Option(
            "--check", help="Check compatibility without writing files"
        ),
    ] = False,
) -> None:
    """Generate versioned Protobuf contracts and typed Python clients."""
    sys.path.insert(0, str(Path.cwd()))
    try:
        boot_app = select_mode(export_startup(application, mode))
        asyncio.run(generate_grpc(boot_app, output, check=check))
    except (FastSproutError, OSError) as error:
        raise CommandArgumentError(str(error)) from error
    finally:
        sys.path.pop(0)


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
