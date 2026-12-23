"""Run project inspection without the application's environment."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from fastsprout.boot.startup import StartupSettings
from fastsprout.core import FastSproutError

__all__ = ["inspect_project"]


def inspect_project(
    settings: StartupSettings,
    project: Path,
    operation: Literal["settings", "docs", "graph"],
    services: bool,
    graph: bool = False,
) -> object:
    """Inspect an application without passing it runtime environment variables."""
    paths = [str(project.resolve())]
    paths.extend(str(Path(path or project).resolve()) for path in sys.path)
    environment: dict[str, str] = {}
    if sys.platform == "win32" and (system_root := os.getenv("SystemRoot")):
        environment["SystemRoot"] = system_root
    worker = "graph_worker" if operation == "graph" else "export_worker"
    with TemporaryDirectory() as temporary:
        output = Path(temporary) / "export.json"
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                f"fastsprout.boot.implementation.{worker}",
                settings.application,
                settings.mode or "",
                str(output),
                json.dumps(paths),
                operation,
                str(services).lower(),
                str(graph).lower(),
            ],
            cwd=temporary,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            message = result.stderr.strip().splitlines()
            raise FastSproutError(
                message[-1] if message else "Project export failed"
            )
        try:
            return json.loads(output.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise FastSproutError("Cannot read export output") from error
