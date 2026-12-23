"""Read optional documentation packaged next to a Python module."""

import inspect
import json
import marshal
import tokenize
from functools import lru_cache
from hashlib import sha256
from importlib.abc import SourceLoader
from importlib.machinery import SourcelessFileLoader
from inspect import getblock
from os.path import isfile
from pathlib import Path
from sys import modules
from types import CodeType, FunctionType, ModuleType
from typing import cast

from fastsprout.core.exceptions import FastSproutError

__all__ = [
    "code_fingerprints",
    "documentation_file",
    "function_source",
    "loaded_source",
    "packaged_documentation",
]


def portable_code(code: CodeType) -> CodeType:
    return code.replace(
        co_filename="",
        co_consts=tuple(
            portable_code(value) if isinstance(value, CodeType) else value
            for value in code.co_consts
        ),
    )


def file_code(path: Path, module_name: str) -> CodeType:
    if path.suffix == ".pyc":
        # A sourceless loader raises ImportError for invalid bytecode.
        return cast(
            CodeType,
            SourcelessFileLoader(module_name, str(path)).get_code(module_name),
        )
    return compile(path.read_bytes(), str(path), "exec", dont_inherit=True)


def code_digest(code: CodeType) -> str:
    return sha256(marshal.dumps(portable_code(code))).hexdigest()


def code_fingerprints(module: ModuleType) -> tuple[str, ...]:
    """Fingerprint normal, -O, and -OO builds of the same source."""
    path = module_path(module)
    if path.suffix == ".pyc":
        raise FastSproutError(
            f"Generating documentation for {module.__name__} requires Python source"
        )
    source = path.read_bytes()
    return tuple(
        code_digest(
            compile(
                source, str(path), "exec", dont_inherit=True, optimize=level
            )
        )
        for level in range(3)
    )


def module_path(module: ModuleType) -> Path:
    origin = getattr(module.__spec__, "origin", None)
    if origin is None or Path(origin).suffix not in (".py", ".pyc"):
        raise FastSproutError(f"Missing file for module {module.__name__}")
    return Path(origin)


def documentation_file(module: ModuleType, kind: str) -> Path:
    return module_path(module).with_suffix(f".fastsprout-{kind}.json")


type FileRevision = tuple[Path, int, int, int, int]


def file_revision(path: Path) -> FileRevision:
    stat = path.stat()
    return path, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino, stat.st_size


def function_codes(module_code: CodeType) -> dict[str, list[CodeType]]:
    codes: dict[str, list[CodeType]] = {}
    pending = [module_code]
    while pending:
        code = pending.pop()
        codes.setdefault(code.co_qualname, []).append(code)
        pending.extend(
            item for item in code.co_consts if isinstance(item, CodeType)
        )
    return codes


@lru_cache(maxsize=256)
def source_snapshot(
    revision: FileRevision,
) -> tuple[list[str], dict[str, list[CodeType]]]:
    path = revision[0]
    with tokenize.open(path) as source:
        lines = source.readlines()
    code = compile("".join(lines), str(path), "exec", dont_inherit=True)
    return lines, function_codes(code)


def loaded_source(function: FunctionType, origin: str) -> str | None:
    try:
        lines, codes = source_snapshot(file_revision(Path(origin)))
        code = function.__code__
        if code in codes.get(function.__qualname__, ()):
            return "".join(getblock(lines[code.co_firstlineno - 1 :]))
    except (
        OSError,
        SyntaxError,
        ValueError,
        RecursionError,
        tokenize.TokenError,
    ):
        return None
    return None


def function_source(function: FunctionType) -> str | None:
    spec = getattr(modules.get(function.__module__), "__spec__", None)
    loader = getattr(spec, "loader", None)
    if isinstance(loader, SourcelessFileLoader):
        return None
    filename = function.__code__.co_filename
    origin = getattr(spec, "origin", None)
    try:
        if (isinstance(loader, SourceLoader) and origin == filename) or (
            origin != filename and isfile(filename)
        ):
            return loaded_source(function, filename)
        return inspect.getsource(function)
    except (OSError, TypeError, ValueError, tokenize.TokenError):
        return None


@lru_cache(maxsize=256)
def read_document(
    name: str, source: FileRevision, metadata: FileRevision
) -> tuple[dict[str, object], dict[str, list[CodeType]]]:
    document = json.loads(metadata[0].read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("module") != name:
        return {}, {}
    code = document.get("code")
    fingerprints = code if isinstance(code, list) else [code]
    module_code = file_code(source[0], name)
    if code_digest(module_code) in fingerprints:
        return document, function_codes(module_code)
    return {}, {}


def packaged_documentation(
    function: FunctionType, kind: str, *, section: str = "functions"
) -> object:
    module = modules.get(function.__module__)
    if module is None:
        return None
    try:
        document, codes = read_document(
            module.__name__,
            file_revision(module_path(module)),
            file_revision(documentation_file(module, kind)),
        )
        if function.__code__ not in codes.get(function.__qualname__, []):
            return None
        entries = document.get(section)
        if isinstance(entries, dict):
            return entries.get(function.__qualname__)
    except (
        OSError,
        ImportError,
        EOFError,
        ValueError,
        SyntaxError,
        RecursionError,
        FastSproutError,
    ):
        return None
    return None
