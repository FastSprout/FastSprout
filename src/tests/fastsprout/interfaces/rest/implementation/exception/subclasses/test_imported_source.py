"""Use verified source when inspecting imported exception constructors."""

import inspect
import linecache
import sys
from collections.abc import Callable
from importlib.abc import SourceLoader
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import FunctionType
from typing import cast

import pytest
from fastapi import HTTPException

from fastsprout.interfaces.common.implementation.metadata import function_source
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)

from .fixtures import MissingHTTPError as ImportedMissingHTTPError


class CustomSourceLoader(SourceFileLoader):
    pass


class AbstractSourceLoader(SourceLoader):
    def __init__(self, name: str, path: str) -> None:
        self.name = name
        self.path = path

    def get_filename(self, fullname: str) -> str:
        return self.path

    def get_data(self, path: str) -> bytes:
        return Path(path).read_bytes()


@pytest.mark.parametrize(
    "loader_type", [CustomSourceLoader, AbstractSourceLoader]
)
def test_custom_source_loader_does_not_use_modified_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    loader_type: Callable[[str, str], SourceLoader],
) -> None:
    # given
    path = tmp_path / "custom_action.py"
    text = (
        "from fastsprout.interfaces.rest import HTTPException\n"
        "def action():\n    raise HTTPException(404)\n"
    )
    path.write_text(text)
    loader = loader_type("custom_action", str(path))
    spec = spec_from_file_location("custom_action", path, loader=loader)
    assert spec is not None
    module = module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    loader.exec_module(module)
    action = cast(FunctionType, vars(module)["action"])
    initial = declared_http_errors(action)
    path.write_text(text.replace("404", "403"))
    linecache.clearcache()

    # when
    after_change = declared_http_errors(action)

    # then
    assert initial == {404}
    assert after_change == set()


def test_imported_constructor_uses_verified_source_when_wrapped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        ImportedMissingHTTPError.__init__,
        "__wrapped__",
        HTTPException,
        raising=False,
    )

    def action() -> None:
        raise ImportedMissingHTTPError()

    assert declared_http_errors(action) == {404}


def test_imported_constructor_uses_verified_source_without_inspect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = inspect.getsource

    def getsource(value: object) -> str:
        if value is ImportedMissingHTTPError.__init__:
            raise OSError("inspect unavailable")
        return original(value)

    monkeypatch.setattr(inspect, "getsource", getsource)

    def action() -> None:
        raise ImportedMissingHTTPError()

    assert declared_http_errors(action) == {404}


def test_imported_constructor_without_verified_source_is_not_guessed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(
        function_source.__globals__, "loaded_source", lambda *_: None
    )

    def action() -> None:
        raise ImportedMissingHTTPError()

    assert declared_http_errors(action) == set()
