"""Initialize Git and install the standard prek workspace hooks."""

import subprocess
import sys
from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path

from fastsprout.core import FastSproutError

__all__ = ["initialize_repository"]


def initialize_repository(project: Path) -> None:
    """Reuse an enclosing repository or initialize one for a standalone module."""
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        run_command(["git", "init", "--quiet"], project)
        repository = project
    else:
        repository = Path(result.stdout.strip())
        if not (repository / ".pre-commit-config.yaml").exists():
            # prek starts workspace discovery at a root with a config file.
            with (
                suppress(FileExistsError),
                (repository / "prek.toml").open(
                    "x", encoding="utf-8"
                ) as config,
            ):
                config.write("repos = []\n")
    run_command(
        [sys.executable, "-m", "prek", "--refresh", "install"], repository
    )


def run_command(command: Sequence[str], directory: Path) -> None:
    result = subprocess.run(
        command, cwd=directory, capture_output=True, text=True, check=False
    )
    if result.returncode:
        raise FastSproutError(
            f"Git/hooks setup failed in {directory}; generated files were kept:\n"
            f"{result.stderr or result.stdout}"
        )
