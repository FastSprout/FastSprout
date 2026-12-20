"""Read installed module entry points and preserve metadata errors."""

import importlib.metadata as metadata
import os
import re
from contextlib import suppress
from csv import reader
from io import StringIO
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Literal

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from fastsprout.boot.constants import (
    ENTRY_POINTS_FILE,
    IMPLEMENTATION_ENTRY_POINT,
    MODULE_ENTRY_POINT,
)
from fastsprout.core import FastSproutError

if TYPE_CHECKING:
    from importlib.metadata._meta import SimplePath

__all__ = [
    "EntryPointError",
    "distribution_name",
    "has_contract_metadata",
    "invalid_header",
    "known_module",
    "module_entry_points",
    "provided_extras",
    "read_contracts",
    "requirements",
]
type EntryPointError = tuple[
    Literal["contract", "implementation", "entry-point"], TypeError | ValueError
]


class FilteredEntryPoints(metadata.Distribution):
    """Keep the standard parser's duplicate entry handling."""

    def __init__(self, source: metadata.Distribution, text: str) -> None:
        self.source = source
        self.text = text

    def read_text(self, filename: str) -> str | None:
        if filename == ENTRY_POINTS_FILE:
            return self.text
        return self.source.read_text(filename)

    def locate_file(self, path: str | os.PathLike[str]) -> "SimplePath":
        return self.source.locate_file(path)


def module_entry_point_text(
    content: str, group: str, *, assignments_only: bool = False
) -> str:
    relevant = False
    lines: list[str] = []
    for line in map(str.strip, content.splitlines()):
        if line.startswith("["):
            relevant = line == f"[{group}]"
        elif assignments_only and "=" not in line:
            continue
        if relevant:
            lines.append(line)
    return "\n".join(lines)


def read_contracts(
    distribution: metadata.Distribution, content: str
) -> tuple[metadata.EntryPoints, EntryPointError | None]:
    try:
        entries = FilteredEntryPoints(
            distribution, module_entry_point_text(content, MODULE_ENTRY_POINT)
        ).entry_points
    except (TypeError, ValueError) as error:
        contracts = FilteredEntryPoints(
            distribution,
            module_entry_point_text(
                content, MODULE_ENTRY_POINT, assignments_only=True
            ),
        ).entry_points
        return contracts, ("contract", error)
    return entries, None


def invalid_header(content: str, group: str) -> bool:
    return any(
        re.fullmatch(
            rf"\[{re.escape(group)}(?:\s+[^\]]*)?|\[{re.escape(group)}\].+",
            line.strip(),
        )
        for line in content.splitlines()
    )


def module_header_error(content: str) -> EntryPointError | None:
    groups: tuple[tuple[Literal["contract", "implementation"], str], ...] = (
        ("contract", MODULE_ENTRY_POINT),
        ("implementation", IMPLEMENTATION_ENTRY_POINT),
    )
    for kind, group in groups:
        if invalid_header(content, group):
            return kind, ValueError(f"Invalid {group} header")
    return None


def read_module_groups(
    distribution: metadata.Distribution, content: str
) -> tuple[metadata.EntryPoints, EntryPointError | None]:
    contracts, error = read_contracts(distribution, content)
    if error is not None:
        return contracts, error
    if (error := module_header_error(content)) is not None:
        return contracts, error
    try:
        implementations = FilteredEntryPoints(
            distribution,
            module_entry_point_text(content, IMPLEMENTATION_ENTRY_POINT),
        ).entry_points
    except (TypeError, ValueError) as cause:
        return contracts, ("implementation", cause)
    return metadata.EntryPoints((*contracts, *implementations)), None


def module_encoding_is_damaged(content: str) -> bool:
    relevant = True
    for line in map(str.strip, content.splitlines()):
        if re.search(r"[\udc80-\udcff]", line):
            if relevant or line.startswith("["):
                return True
        elif line.startswith("["):
            relevant = not line.endswith("]") or line[1:-1] in (
                MODULE_ENTRY_POINT,
                IMPLEMENTATION_ENTRY_POINT,
            )
    return False


def selected_header_error(
    distribution: metadata.Distribution, entries: metadata.EntryPoints
) -> EntryPointError | None:
    if entries.select(group=MODULE_ENTRY_POINT):
        return module_header_error(
            distribution.read_text(ENTRY_POINTS_FILE) or ""
        )
    return None


def module_entry_points(
    distribution: metadata.Distribution,
) -> tuple[metadata.EntryPoints, EntryPointError | None]:
    try:
        entries = distribution.entry_points
        return entries, selected_header_error(distribution, entries)
    except UnicodeDecodeError as error:
        content = error.object.decode(error.encoding, errors="surrogateescape")
        if not module_encoding_is_damaged(content):
            return read_module_groups(distribution, content)
        contracts, _ = read_contracts(distribution, content)
        return metadata.EntryPoints(
            entry
            for entry in contracts
            if entry.name.isprintable() and entry.value.isprintable()
        ), ("entry-point", error)
    except (TypeError, ValueError):
        text = distribution.read_text(ENTRY_POINTS_FILE)
        if text is None:
            raise
    return read_module_groups(distribution, text)


def check_recorded_entry_points(
    distribution: metadata.Distribution, name: str
) -> None:
    try:
        record = distribution.read_text("RECORD") or ""
    except (OSError, UnicodeDecodeError):
        return
    rows = reader(StringIO(record)) if ENTRY_POINTS_FILE in record else ()
    try:
        for path in (PurePosixPath(row[0]) for row in rows if row):
            if (
                len(path.parts) == 2
                and path.parent.suffix == ".dist-info"
                and path.name == ENTRY_POINTS_FILE
            ):
                # importlib.metadata can report a failed read as no entries.
                with suppress(UnicodeDecodeError):
                    distribution.locate_file(path).read_text()
    except OSError as error:
        raise FastSproutError(
            f"Invalid module entry-point metadata in {name}"
        ) from error


def distribution_name(
    distribution: metadata.Distribution,
) -> tuple[str | None, UnicodeDecodeError | None]:
    try:
        return distribution.metadata.get("Name"), None
    except UnicodeDecodeError as error:
        return None, error


def has_contract_metadata(
    entries: metadata.EntryPoints, error: EntryPointError | None
) -> bool:
    return bool(
        entries.select(group=MODULE_ENTRY_POINT)
        or (error is not None and error[0] != "implementation")
    )


def check_distribution_name(
    distribution: metadata.Distribution, name: str
) -> None:
    declared_name, metadata_error = distribution_name(distribution)
    if metadata_error is not None:
        raise FastSproutError(
            f"Cannot read distribution metadata for {name}"
        ) from metadata_error
    if declared_name and canonicalize_name(declared_name) == name:
        return
    if not has_contract_metadata(*module_entry_points(distribution)):
        return
    if not declared_name:
        raise FastSproutError(
            f"Missing distribution name for required module {name}"
        )
    raise FastSproutError(
        f"Distribution name mismatch: expected {name}, got {declared_name}"
    )


def check_unmatched_entry_points(
    distribution: metadata.Distribution, name: str
) -> None:
    check_recorded_entry_points(distribution, name)
    entries, invalid = module_entry_points(distribution)
    if invalid is not None:
        kind, cause = invalid
        raise FastSproutError(
            f"Invalid module {kind} metadata in {name}"
        ) from cause
    try:
        content = distribution.read_text(ENTRY_POINTS_FILE) or ""
    except UnicodeDecodeError as error:
        content = error.object.decode(error.encoding, errors="replace")
    if module_header_error(content) is not None:
        raise FastSproutError(f"Invalid module entry-point metadata in {name}")
    if entries.select(group=IMPLEMENTATION_ENTRY_POINT) and not entries.select(
        group=MODULE_ENTRY_POINT
    ):
        raise FastSproutError(f"Missing module contract entry point in {name}")


def known_module(name: str, discovered: bool) -> bool:
    try:
        distribution = metadata.distribution(name)
    except metadata.PackageNotFoundError as error:
        if discovered:
            return True
        raise FastSproutError(
            f"Missing required distribution {name}"
        ) from error
    check_distribution_name(distribution, name)
    if not discovered:
        check_unmatched_entry_points(distribution, name)
    return discovered


def requirements(
    distribution: metadata.Distribution, extra: str
) -> list[Requirement]:
    result: list[Requirement] = []
    for text in distribution.requires or ():
        try:
            requirement = Requirement(text)
        except InvalidRequirement as error:
            raise FastSproutError(
                f"Invalid dependency in {distribution.metadata['Name']}: {text}"
            ) from error
        if requirement.marker is None or requirement.marker.evaluate(
            {"extra": extra}
        ):
            result.append(requirement)
    return result


def provided_extras(
    distribution: metadata.Distribution, requested: set[str]
) -> list[str]:
    field = "Provides-Extra"
    values = distribution.metadata.get_all(field) if requested else None
    declared = {canonicalize_name(extra) for extra in values or ()}
    return sorted(declared.intersection(map(canonicalize_name, requested)))
