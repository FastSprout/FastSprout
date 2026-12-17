"""Use verified source when inspecting imported exception constructors."""

import inspect

import pytest
from fastapi import HTTPException

from fastsprout.interfaces.common.implementation.metadata import function_source
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)

from .fixtures import MissingHTTPError as ImportedMissingHTTPError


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
