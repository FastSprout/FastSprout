"""Match selected facades to contracts under damaged entry-point headers."""

import importlib.metadata as metadata
import sys
from collections.abc import Sequence
from contextlib import suppress
from inspect import getattr_static
from pathlib import Path
from types import ModuleType

from packaging.utils import canonicalize_name

from fastsprout.boot.constants import ENTRY_POINTS_FILE, MODULE_ENTRY_POINT
from fastsprout.core import FastSproutError
from fastsprout.modular.implementation.package_discovery import owns_source

from .entry_points import (
    EntryPointError,
    distribution_name,
    invalid_header,
    module_entry_points,
    read_contracts,
)

__all__ = [
    "safe_entry_points",
    "validate_selected_header",
    "validate_selected_source",
]


def safe_entry_points(
    distribution: metadata.Distribution,
) -> tuple[metadata.EntryPoints, EntryPointError | None]:
    try:
        return module_entry_points(distribution)
    except OSError as error:
        return metadata.EntryPoints(), ("entry-point", error)


def raise_selected_error(
    distribution: metadata.Distribution, error: EntryPointError
) -> None:
    name, _ = distribution_name(distribution)
    if not name:
        raise FastSproutError(
            "Cannot identify distribution for selected module"
        ) from error[1]
    raise FastSproutError(
        f"Invalid module {error[0]} metadata in {canonicalize_name(name)}"
    ) from error[1]


def validate_selected_source(
    distribution: metadata.Distribution,
    selected: Sequence[type[object]],
    error: EntryPointError | None,
) -> None:
    if error is None:
        return
    for facade in selected:
        module = sys.modules.get(facade.__module__)
        source = (
            vars(module).get("__file__")
            if isinstance(module, ModuleType)
            else None
        )
        if not isinstance(source, str):
            continue
        with suppress(OSError):
            if owns_source(distribution, Path(source).resolve()):
                raise_selected_error(distribution, error)


def damaged_contract_text(content: str) -> str:
    relevant = False
    lines: list[str] = []
    for line in content.splitlines():
        if line.strip().startswith("["):
            relevant = invalid_header(line, MODULE_ENTRY_POINT)
            if relevant:
                lines.append(f"[{MODULE_ENTRY_POINT}]")
        elif relevant:
            lines.append(line)
    return "\n".join(lines)


def matches_facade(
    entry: metadata.EntryPoint, selected: Sequence[type[object]]
) -> bool:
    try:
        module, attr = entry.module, entry.attr
    except (AttributeError, AssertionError):
        return False
    if attr is None:
        return False
    if any(
        (facade.__module__, facade.__qualname__) == (module, attr)
        for facade in selected
    ):
        return True
    target: object = sys.modules.get(module)
    for name in attr.split("."):
        target = getattr_static(target, name, None)
    return any(target is facade for facade in selected)


def validate_selected_header(
    distribution: metadata.Distribution, selected: Sequence[type[object]]
) -> None:
    try:
        content = distribution.read_text(ENTRY_POINTS_FILE) or ""
    except (OSError, UnicodeDecodeError):
        return
    if not invalid_header(content, MODULE_ENTRY_POINT):
        return
    entries, _ = read_contracts(distribution, damaged_contract_text(content))
    if not any(matches_facade(entry, selected) for entry in entries):
        return
    error = ValueError(f"Invalid {MODULE_ENTRY_POINT} header")
    raise_selected_error(distribution, ("contract", error))
