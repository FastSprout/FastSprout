"""Write generated references and track copied module documentation."""

import json
from base64 import b64decode
from binascii import Error as Base64Error
from pathlib import Path, PurePosixPath

from fastsprout.core import FastSproutError

__all__ = ["write_documentation"]


def document_path(root: Path, name: str) -> Path:
    parts = PurePosixPath(name).parts
    if (
        len(parts) < 2
        or PurePosixPath(name).is_absolute()
        or any(part in (".", "..") or "\\" in part for part in parts)
        or not parts[0][0].isalnum()
    ):
        raise FastSproutError(f"Invalid documentation path: {name}")
    target = root.joinpath(*parts)
    if not target.resolve().is_relative_to(root.resolve()):
        raise FastSproutError(f"Invalid documentation path: {name}")
    return target


def decoded_files(value: object, root: Path) -> dict[str, bytes]:
    if not isinstance(value, dict):
        raise FastSproutError("Invalid documentation export output")
    decoded: dict[str, bytes] = {}
    for name, contents in value.items():
        if not isinstance(name, str) or not isinstance(contents, str):
            raise FastSproutError("Invalid documentation export output")
        document_path(root, name)
        try:
            decoded[name] = b64decode(contents, validate=True)
        except (Base64Error, ValueError) as error:
            raise FastSproutError(
                "Invalid documentation export output"
            ) from error
    return decoded


def previous_files(manifest: Path, root: Path) -> set[str]:
    if not manifest.exists():
        return set()
    try:
        previous: object = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise FastSproutError(
            "Invalid module documentation manifest"
        ) from error
    if not isinstance(previous, list) or not all(
        isinstance(item, str) for item in previous
    ):
        raise FastSproutError("Invalid module documentation manifest")
    for name in previous:
        document_path(root, name)
    return set(previous)


def parse_export(
    value: object, root: Path
) -> tuple[str, dict[str, bytes], str]:
    if (
        not isinstance(value, list)
        or len(value) != 3
        or not isinstance(value[0], str)
        or not isinstance(value[2], str)
    ):
        raise FastSproutError("Invalid documentation export output")
    return value[0], decoded_files(value[1], root), value[2]


def check_conflicts(
    root: Path, documents: dict[str, bytes], previous: set[str]
) -> None:
    for name in documents.keys() - previous:
        if document_path(root, name).exists():
            raise FastSproutError(
                f"Module documentation would overwrite {name}"
            )


def write_documentation(project: Path, value: object) -> None:
    """Replace generated references without touching authored project guides."""
    generated = project / "docs" / "generated"
    root = generated / "modules"
    manifest = root / ".fastsprout-manifest.json"
    reference, documents, settings = parse_export(value, root)
    previous = previous_files(manifest, root)
    check_conflicts(root, documents, previous)
    for name in previous - documents.keys():
        document_path(root, name).unlink(missing_ok=True)
    for name, contents in documents.items():
        target = document_path(root, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)
    if documents or previous:
        root.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps(sorted(documents)), encoding="utf-8")
    generated.mkdir(parents=True, exist_ok=True)
    (generated / "api.md").write_text(reference, encoding="utf-8")
    (generated / "configuration.md").write_text(settings, encoding="utf-8")
