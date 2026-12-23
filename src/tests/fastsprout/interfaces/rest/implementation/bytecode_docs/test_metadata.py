import importlib.util
import json
import os
import py_compile
import sys
from pathlib import Path
from types import ModuleType

import pytest
from fastapi import HTTPException

import fastsprout.interfaces.common.implementation.contract as contract
import fastsprout.interfaces.rest.metadata as rest_metadata
from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.common.implementation.metadata import (
    packaged_documentation,
)
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)
from fastsprout.interfaces.rest.metadata import write_exception_docs

from .fixtures import load_module


@pytest.mark.parametrize("source", ["def broken syntax", "value = 1"])
def test_non_function_source_has_no_packaged_description(source: str) -> None:
    assert rest_metadata.source_description(source) is None


def test_unrelated_objects_do_not_block_packaged_docs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "bytecode_facade.py"
    source.write_text(
        "from fastapi import HTTPException\n"
        "def action():\n"
        '    """Read the item."""\n'
        "    raise HTTPException(418)\n"
        "def unrelated(): pass\n"
        "unrelated.__wrapped__ = unrelated\n"
        "class Dynamic:\n"
        "    def __getattribute__(self, name):\n"
        "        raise AssertionError(f'Unexpected attribute {name}')\n"
        "dynamic = Dynamic()\n"
        "def indirect(): pass\n"
        "indirect.__wrapped__ = dynamic\n"
        "class DynamicMeta(type):\n"
        "    def __getattribute__(cls, name):\n"
        "        raise AssertionError(f'Unexpected class attribute {name}')\n"
        "class DynamicClass(metaclass=DynamicMeta): pass\n"
    )
    module = load_module(source, monkeypatch)

    document = json.loads(write_exception_docs(module).read_text())

    assert document["descriptions"] == {"action": "Read the item."}
    assert document["functions"]["action"] == [
        ["fastapi.exceptions", "HTTPException", 418]
    ]


def test_bytecode_docs_cannot_be_overwritten_without_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "bytecode_facade.py"
    source.write_text('def action():\n    """Read the item."""\n')
    metadata = write_exception_docs(load_module(source, monkeypatch))
    expected = metadata.read_bytes()
    compiled = source.with_suffix(".pyc")
    py_compile.compile(
        str(source), cfile=str(compiled), doraise=True, optimize=2
    )
    source.unlink()

    with pytest.raises(FastSproutError, match="requires Python source"):
        write_exception_docs(load_module(compiled, monkeypatch))

    assert metadata.read_bytes() == expected


def test_bytecode_docs_ignore_a_stale_compiler_source_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "bytecode_facade.py"
    source.write_text(
        "from fastapi import HTTPException\n"
        "def action():\n"
        "    raise HTTPException(418)\n"
    )
    write_exception_docs(load_module(source, monkeypatch))
    compiled = source.with_suffix(".pyc")
    py_compile.compile(str(source), cfile=str(compiled), doraise=True)
    source.write_text(source.read_text().replace("418", "409"))

    installed = load_module(compiled, monkeypatch)

    assert declared_http_errors(installed.action) == {418}


@pytest.mark.parametrize("preserve_timestamp", [False, True])
def test_edited_source_does_not_document_an_unloaded_action(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, preserve_timestamp: bool
) -> None:
    source = tmp_path / "source_facade.py"
    source.write_text(
        "from fastapi import HTTPException\n"
        "def action():\n"
        "    raise HTTPException(418)\n"
    )
    module = load_module(source, monkeypatch)
    assert declared_http_errors(module.action) == {418}

    previous = source.stat()
    source.write_text(source.read_text().replace("418", "409"))
    if preserve_timestamp:
        os.utime(source, ns=(previous.st_atime_ns, previous.st_mtime_ns))

    with pytest.raises(HTTPException) as raised:
        module.action()
    assert raised.value.status_code == 418
    assert declared_http_errors(module.action) == set()
    Path(importlib.util.cache_from_source(str(source))).unlink(missing_ok=True)
    assert declared_http_errors(load_module(source, monkeypatch).action) == {
        409
    }
    source.write_text("def broken syntax\n")
    assert declared_http_errors(module.action) == set()


def test_object_without_function_has_no_packaged_description() -> None:
    class Native:
        pass

    assert contract.action_description(Native(), "rest") is None


def test_in_memory_module_has_no_packaged_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    module = ModuleType("in_memory")
    exec("def item(): return None", vars(module))
    function = module.item

    # when
    unregistered = packaged_documentation(function, "rest")
    monkeypatch.setitem(sys.modules, module.__name__, module)
    registered = packaged_documentation(function, "rest")

    # then
    assert unregistered is registered is None
    with pytest.raises(
        FastSproutError, match="Missing file for module in_memory"
    ):
        write_exception_docs(module)


def test_invalid_source_after_packaging_discards_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    source = tmp_path / "bytecode_facade.py"
    source.write_text(
        "from fastapi import HTTPException\n"
        "def item(): raise HTTPException(418)\n"
    )
    module = load_module(source, monkeypatch)
    write_exception_docs(module)
    assert packaged_documentation(module.item, "rest") == [
        ["fastapi.exceptions", "HTTPException", 418]
    ]
    source.write_text("def broken syntax\n")

    # when
    document = packaged_documentation(module.item, "rest")

    # then
    assert document is None


def test_replaced_bytecode_does_not_change_loaded_action_docs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "bytecode_facade.py"
    compiled = source.with_suffix(".pyc")

    def package(status: int) -> None:
        source.write_text(
            "from fastapi import HTTPException\n"
            "def item():\n"
            f'    """Return {status}."""\n'
            f"    raise HTTPException({status})\n"
        )
        Path(importlib.util.cache_from_source(str(source))).unlink(
            missing_ok=True
        )
        write_exception_docs(load_module(source, monkeypatch))
        py_compile.compile(
            str(source), cfile=str(compiled), doraise=True, optimize=2
        )
        source.unlink()

    package(418)
    loaded = load_module(compiled, monkeypatch)
    assert packaged_documentation(loaded.item, "rest") == [
        ["fastapi.exceptions", "HTTPException", 418]
    ]

    package(409)
    monkeypatch.setitem(sys.modules, loaded.__name__, loaded)

    assert packaged_documentation(loaded.item, "rest") is None
    assert (
        packaged_documentation(loaded.item, "rest", section="descriptions")
        is None
    )
    refreshed = load_module(compiled, monkeypatch)
    assert packaged_documentation(refreshed.item, "rest") == [
        ["fastapi.exceptions", "HTTPException", 409]
    ]
    assert (
        packaged_documentation(refreshed.item, "rest", section="descriptions")
        == "Return 409."
    )


def test_packaged_actions_share_cached_document_and_notice_edits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "bytecode_facade.py"
    source.write_text(
        "from fastapi import HTTPException\n"
        "def item(): raise HTTPException(418)\n"
        "def other(): raise HTTPException(404)\n"
    )
    module = load_module(source, monkeypatch)
    path = write_exception_docs(module)
    document = json.loads(path.read_text())
    reads = []
    read_text = Path.read_text
    read_bytes = Path.read_bytes

    def read_metadata(file: Path, *, encoding: str) -> str:
        reads.append(file)
        return read_text(file, encoding=encoding)

    def read_source(file: Path) -> bytes:
        reads.append(file)
        return read_bytes(file)

    monkeypatch.setattr(Path, "read_text", read_metadata)
    monkeypatch.setattr(Path, "read_bytes", read_source)

    assert packaged_documentation(module.item, "rest") == [
        ["fastapi.exceptions", "HTTPException", 418]
    ]
    assert packaged_documentation(module.other, "rest") == [
        ["fastapi.exceptions", "HTTPException", 404]
    ]
    assert reads == [path, source]

    document["functions"]["other"][0][2] = 410
    path.write_text(json.dumps(document, sort_keys=True))

    assert packaged_documentation(module.other, "rest") == [
        ["fastapi.exceptions", "HTTPException", 410]
    ]
