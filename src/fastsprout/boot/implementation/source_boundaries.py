"""Identify source files owned by selected installed modules."""

from collections.abc import Sequence
from importlib.metadata import Distribution
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from fastsprout.boot.constants import MODULE_ENTRY_POINT

from .entry_points import module_entry_points

__all__ = ["SourceBoundaries", "source_boundaries"]


class SourceBoundaries(NamedTuple):
    owners: dict[str, set[str]]
    facades: set[str]
    packages: set[str]
    roots: dict[str, set[str]]
    paths: dict[str, set[Path]]


def module_name(path: PurePosixPath) -> tuple[str, bool] | None:
    if path.suffix not in {".py", ".pyi"}:
        return None
    package = path.stem == "__init__"
    parts = path.parts[:-1] if package else (*path.parts[:-1], path.stem)
    if not parts or not all(part.isidentifier() for part in parts):
        return None
    return ".".join(parts), package


def distribution_sources(
    distribution: Distribution,
) -> tuple[set[str], Sequence[PurePosixPath]] | None:
    try:
        entries, error = module_entry_points(distribution)
        public = {
            entry.module for entry in entries.select(group=MODULE_ENTRY_POINT)
        }
        files = distribution.files or []
    except (OSError, UnicodeError, AttributeError, TypeError, ValueError):
        return None
    return (public, files) if error is None else None


def record_sources(
    owner: str,
    files: Sequence[PurePosixPath],
    owners: dict[str, set[str]],
    packages: set[str],
    roots: dict[str, set[str]],
) -> None:
    for path in files:
        if (found := module_name(path)) is not None:
            name, package = found
            owners.setdefault(name, set()).add(owner)
            if package:
                packages.add(name)
            if path.suffix == ".py":
                roots.setdefault(owner, set()).add(name.partition(".")[0])


def record_paths(
    distribution: Distribution,
    files: Sequence[PurePosixPath],
    paths: dict[str, set[Path]],
) -> None:
    for path in files:
        if path.suffix == ".py" and (found := module_name(path)):
            try:
                location = Path(str(distribution.locate_file(path)))
            except (OSError, UnicodeError, TypeError, ValueError):
                continue
            paths.setdefault(found[0], set()).add(location)


def source_boundaries(
    distributions: dict[str, Distribution],
) -> SourceBoundaries:
    owners: dict[str, set[str]] = {}
    facades: set[str] = set()
    packages: set[str] = set()
    roots: dict[str, set[str]] = {}
    paths: dict[str, set[Path]] = {}
    for owner, distribution in distributions.items():
        if (sources := distribution_sources(distribution)) is None:
            continue
        public, files = sources
        facades.update(public)
        record_sources(owner, files, owners, packages, roots)
        record_paths(distribution, files, paths)
    return SourceBoundaries(owners, facades, packages, roots, paths)
