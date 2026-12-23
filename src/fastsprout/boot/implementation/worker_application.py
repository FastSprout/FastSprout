"""Load a project in an isolated inspection process."""

import json
import sys
from pathlib import Path

from fastsprout.boot.startup import StartupSettings, select_mode
from fastsprout.core import FastSproutError

from .runtime import Boot

__all__ = ["worker_application"]


def worker_application(application: str, mode: str, search_paths: str) -> Boot:
    """Select a Boot using the supplied project and package paths."""
    paths: object = json.loads(search_paths)
    if not isinstance(paths, list) or not all(
        isinstance(path, str) for path in paths
    ):
        raise FastSproutError("Invalid project export search path")
    sys.path[:] = list(
        dict.fromkeys(str(Path(path).resolve()) for path in (*paths, *sys.path))
    )
    return select_mode(
        StartupSettings(application=application, mode=mode or None)
    )
