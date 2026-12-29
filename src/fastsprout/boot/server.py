"""Recreate a worker from the same application declaration as the parent."""

from __future__ import annotations

import json
import os
from tempfile import TemporaryFile
from typing import TYPE_CHECKING

from fastsprout.core import FastSproutError, TypeAdapter
from fastsprout.interfaces.cli.declaration import arguments
from fastsprout.interfaces.common.protocols.network import WorkerGroupable

from .implementation import Boot
from .startup import StartupSettings, select_mode

if TYPE_CHECKING:
    from starlette.applications import Starlette

__all__ = ["create_app", "start_workers", "worker_group"]


def worker_group(boot: Boot) -> WorkerGroupable | None:
    groups = [
        item
        for item in boot.adapters
        if isinstance(item, WorkerGroupable) and item.requires_workers
    ]
    if not groups:
        return None
    if len(groups) > 1:
        raise FastSproutError("Only one group can own the worker process")
    return groups[0]


def start_workers(
    group: WorkerGroupable, startup: StartupSettings, *, shared: bool
) -> None:
    def environment() -> dict[str, str]:
        values = os.environ.copy()
        values["FASTSPROUT_BOOT_APPLICATION"] = startup.application
        if startup.mode is None:
            values.pop("FASTSPROUT_BOOT_MODE", None)
        else:
            values["FASTSPROUT_BOOT_MODE"] = startup.mode
        values["FASTSPROUT_BOOT_COMMAND_FD"] = str(command.fileno())
        return values

    # Forked workers share the file offset. Only the first can read the command.
    with TemporaryFile() as command:
        command.write(json.dumps(arguments.get(())).encode())
        command.seek(0)
        os.set_inheritable(command.fileno(), True)
        group.start_workers(
            "fastsprout.boot.server:create_app()", environment, shared=shared
        )


def create_app() -> Starlette:
    """Load the selected application in each worker."""
    options: dict[str, str] = {}
    startup = StartupSettings(**options)
    selected = select_mode(startup)
    group = worker_group(selected)
    if group is None:
        raise FastSproutError("Selected Boot has no worker group")
    if descriptor := os.environ.pop("FASTSPROUT_BOOT_COMMAND_FD", None):
        with os.fdopen(int(descriptor), "rb") as stream:
            command = stream.read()
        if command:
            arguments.set(TypeAdapter(tuple[str, ...]).validate_json(command))
        else:
            selected.adapters = tuple(
                item
                for item in selected.adapters
                if not getattr(item, "uses_terminal", False)
            )
    return group.asgi(selected)
