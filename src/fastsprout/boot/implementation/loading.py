"""Load module entry points and identify selected contracts."""

import importlib.metadata as metadata
import sys
from collections.abc import Iterable, Sequence
from inspect import getattr_static
from typing import TypeGuard

from packaging.utils import canonicalize_name

from fastsprout.boot.constants import ENTRY_POINTS_FILE, MODULE_ENTRY_POINT
from fastsprout.core import FastSproutError
from fastsprout.modular import Facadeable

from .entry_points import (
    EntryPointError,
    distribution_name,
    invalid_header,
    module_entry_points,
    read_contracts,
)

__all__ = [
    "discovered_facade",
    "is_facade",
    "load_entry",
    "load_facade",
    "safe_entry_points",
    "validate_selected_header",
]


def is_facade(value: object) -> TypeGuard[type[Facadeable]]:
    if not isinstance(value, type):
        return False
    try:
        return callable(getattr(value, "__help__", None))
    except (Exception, SystemExit) as error:
        raise FastSproutError("Cannot inspect facade contract") from error


def load_entry(entry: metadata.EntryPoint) -> object:
    try:
        return entry.load()
    except (Exception, SystemExit) as error:
        raise FastSproutError(
            f"Cannot load entry point {entry.name}: {entry.value}"
        ) from error


def load_facade(entry: metadata.EntryPoint) -> type[Facadeable]:
    candidate = load_entry(entry)
    try:
        if is_facade(candidate):
            return candidate
    except FastSproutError as error:
        raise FastSproutError(
            f"Invalid facade entry point: {entry.name}"
        ) from error.__cause__
    raise FastSproutError(f"Invalid facade entry point: {entry.name}")


def loaded_entry(entry: metadata.EntryPoint) -> object:
    try:
        module, attr = entry.module, entry.attr
    except (AttributeError, AssertionError):
        return None
    if attr is None:
        return None
    target: object = sys.modules.get(module)
    for name in attr.split("."):
        target = getattr_static(target, name, None)
    return target


def discovered_facade(
    entry: metadata.EntryPoint, selected: Iterable[type[Facadeable]]
) -> type[Facadeable] | None:
    try:
        return load_facade(entry)
    except FastSproutError:
        target = loaded_entry(entry)
        if any(target is facade for facade in selected):
            raise
        return None


def safe_entry_points(
    distribution: metadata.Distribution,
) -> tuple[metadata.EntryPoints, EntryPointError | None]:
    try:
        return module_entry_points(distribution)
    except (OSError, UnicodeDecodeError) as error:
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
    target = loaded_entry(entry)
    return any(target is facade for facade in selected)


def validate_selected_header(
    distribution: metadata.Distribution,
    selected: Sequence[type[object]],
    read_error: EntryPointError | None,
) -> None:
    try:
        content = distribution.read_text(ENTRY_POINTS_FILE) or ""
    except (OSError, UnicodeDecodeError):
        return
    if invalid_header(content, MODULE_ENTRY_POINT):
        content = damaged_contract_text(content)
        read_error = (
            "contract",
            ValueError(f"Invalid {MODULE_ENTRY_POINT} header"),
        )
    if read_error is None:
        return
    entries, _ = read_contracts(distribution, content)
    if any(matches_facade(entry, selected) for entry in entries):
        raise_selected_error(distribution, read_error)
