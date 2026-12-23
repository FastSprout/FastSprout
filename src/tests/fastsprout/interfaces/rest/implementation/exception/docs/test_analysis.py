import inspect
from http import HTTPStatus

import pytest
from fastapi import HTTPException

from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)

http_error = HTTPException


def test_static_analysis_ignores_nested_definitions_and_handles_finally() -> (
    None
):
    async def action() -> None:
        async def nested() -> None:
            raise HTTPException(401)

        class Nested:
            def run(self) -> None:
                raise HTTPException(402)

        try:
            pass
        finally:
            if nested and Nested:
                raise HTTPException(499)

    assert declared_http_errors(action) == {499}


def test_static_analysis_handles_exception_tuples_and_captured_handlers() -> (
    None
):
    unknown = ValueError

    def action() -> None:
        try:
            raise HTTPException(401)
        except (ValueError, HTTPException):
            pass
        try:
            raise HTTPException(402)
        except (ValueError, KeyError):
            pass
        try:
            raise HTTPException(403)
        except unknown:
            pass

    assert declared_http_errors(action) == {402, 403}


def test_static_analysis_does_not_resolve_shadowed_names() -> None:
    def action() -> None:
        http_error = ValueError

        def nested() -> object:
            return http_error

        if nested:
            raise http_error(404)

    assert declared_http_errors(action) == set()


def test_static_analysis_finds_success_statuses() -> None:
    def action() -> None:
        raise HTTPException(HTTPStatus.OK)

    assert declared_http_errors(action) == {200}


def test_static_analysis_handles_unavailable_or_unusable_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def action() -> None:
        raise HTTPException(404)

    def missing_source(action: object) -> str:
        del action
        raise OSError("source unavailable")

    monkeypatch.setattr(inspect, "getsource", missing_source)
    assert declared_http_errors(action) == set()
    monkeypatch.setattr(inspect, "getsource", lambda _: "invalid !")
    assert declared_http_errors(action) == set()
    monkeypatch.setattr(inspect, "getsource", lambda _: "def other(): pass")
    assert declared_http_errors(action) == set()
    monkeypatch.setattr(
        inspect,
        "getsource",
        lambda _: (
            "def action():\n    try: raise HTTPException(404)\n    except: pass"
        ),
    )
    assert declared_http_errors(action) == set()
    assert declared_http_errors(object()) == set()


def test_static_analysis_ignores_unknown_status_and_handles_bound_methods(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Actions:
        def action(self) -> None:
            raise HTTPException(404)

    monkeypatch.setattr(
        inspect,
        "getsource",
        lambda _: "def action(self): raise HTTPException()",
    )
    assert declared_http_errors(Actions().action) == set()


def test_exception_groups_and_nonstandard_http_status() -> None:
    def action() -> None:
        try:
            raise ExceptionGroup("errors", [ValueError()])
        except* ValueError:
            raise HTTPException(499) from None

    assert declared_http_errors(action) == {499}
