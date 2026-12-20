"""Match selected facades to contracts under damaged entry-point headers."""

import importlib.metadata as metadata

from packaging.utils import canonicalize_name

from fastsprout.boot.constants import ENTRY_POINTS_FILE, MODULE_ENTRY_POINT
from fastsprout.core import FastSproutError

from .entry_points import (
    distribution_name,
    invalid_header,
    read_contracts,
)

__all__ = ["validate_selected_header"]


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
    entry: metadata.EntryPoint, selected: set[tuple[str, str]]
) -> bool:
    try:
        return (entry.module, entry.attr) in selected
    except AttributeError:
        return False


def validate_selected_header(
    distribution: metadata.Distribution, selected: set[tuple[str, str]]
) -> None:
    try:
        content = distribution.read_text(ENTRY_POINTS_FILE) or ""
    except UnicodeDecodeError:
        return
    if not invalid_header(content, MODULE_ENTRY_POINT):
        return
    entries, _ = read_contracts(distribution, damaged_contract_text(content))
    if not any(matches_facade(entry, selected) for entry in entries):
        return
    error = ValueError(f"Invalid {MODULE_ENTRY_POINT} header")
    name, _ = distribution_name(distribution)
    if not name:
        raise FastSproutError(
            "Cannot identify distribution for selected module"
        ) from error
    raise FastSproutError(
        f"Invalid module contract metadata in {canonicalize_name(name)}"
    ) from error
