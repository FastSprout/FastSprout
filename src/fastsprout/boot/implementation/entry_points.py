"""Recover readable module entries from damaged distribution metadata."""

import importlib.metadata as metadata
import os
from csv import reader
from importlib.resources.abc import Traversable
from io import StringIO
from pathlib import Path, PurePosixPath
from typing import cast
from zipfile import Path as ZipPath

from fastsprout.boot.constants import (
    IMPLEMENTATION_ENTRY_POINT,
    MODULE_ENTRY_POINT,
)
from fastsprout.core import FastSproutError

__all__ = ["check_recorded_entry_points", "read_entry_points"]

ENTRY_POINTS_FILE = "entry_points.txt"
MODULE_GROUPS = frozenset((MODULE_ENTRY_POINT, IMPLEMENTATION_ENTRY_POINT))


class RecoveredEntries(metadata.Distribution):
    """Feed readable module lines back to the standard entry-point parser."""

    def __init__(self, source: metadata.Distribution, content: str) -> None:
        self.source = source
        self.content = content

    def read_text(self, filename: str) -> str | None:
        if filename == ENTRY_POINTS_FILE:
            return self.content
        return self.source.read_text(filename)

    def locate_file(self, path: str | os.PathLike[str]) -> Path | ZipPath:
        return cast(Path | ZipPath, self.source.locate_file(path))


def recover_module_lines(content: str) -> tuple[str, bool]:
    lines: list[str] = []
    relevant = False
    damaged = False
    for line in map(str.strip, content.splitlines()):
        invalid = any("\udc80" <= char <= "\udcff" for char in line)
        if line.startswith("["):
            relevant = line.endswith("]") and line[1:-1] in MODULE_GROUPS
        if invalid or (
            line and not line.startswith(("#", "[")) and "=" not in line
        ):
            damaged |= relevant or line.startswith("[fastsprout.")
        elif relevant:
            lines.append(line)
    return "\n".join(lines), damaged


def read_entry_points(
    distribution: metadata.Distribution,
) -> tuple[metadata.EntryPoints, TypeError | ValueError | None]:
    try:
        return distribution.entry_points, None
    except UnicodeDecodeError as error:
        content = error.object.decode(error.encoding, errors="surrogateescape")
        return recover_entry_points(distribution, content, error)
    except (TypeError, ValueError) as error:
        return recover_entry_points(
            distribution, distribution.read_text(ENTRY_POINTS_FILE) or "", error
        )


def recover_entry_points(
    distribution: metadata.Distribution,
    content: str,
    error: TypeError | ValueError,
) -> tuple[metadata.EntryPoints, TypeError | ValueError | None]:
    lines, damaged = recover_module_lines(content)
    entries = RecoveredEntries(distribution, lines).entry_points
    return entries, error if damaged else None


def check_recorded_entry_points(
    distribution: metadata.Distribution, name: str
) -> None:
    # importlib.metadata returns no entries for a missing or unreadable file.
    try:
        record = distribution.read_text("RECORD") or ""
        if ENTRY_POINTS_FILE not in record:
            return
        for path in (
            PurePosixPath(row[0]) for row in reader(StringIO(record)) if row
        ):
            if len(path.parts) == 2 and path.match(
                "*.dist-info/entry_points.txt"
            ):
                cast(Traversable, distribution.locate_file(path)).read_bytes()
    except (OSError, UnicodeDecodeError) as error:
        raise FastSproutError(
            f"Unreadable module entry-point metadata in {name}"
        ) from error
