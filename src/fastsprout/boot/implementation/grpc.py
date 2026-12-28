"""Inspect the selected network without starting servers or console commands."""

from pathlib import Path

from fastsprout.core import FastSproutError

from ..protocols.generation import GRPCExportable, NetworkExportable
from .runtime import Boot, activate_modules

__all__ = ["generate_grpc"]


async def generate_grpc(boot: Boot, output: Path, *, check: bool) -> None:
    targets = [
        (group, listener)
        for group in boot.adapters
        if isinstance(group, NetworkExportable)
        for listener in group.listeners.values()
        if isinstance(listener, GRPCExportable)
    ]
    if len(targets) != 1:
        raise FastSproutError("Select a Boot mode with one gRPC listener")
    group, listener = targets[0]
    async with activate_modules((group,), boot.internal, boot.modules) as host:
        listener.generate_grpc(host.bound_actions(group), output, check=check)
