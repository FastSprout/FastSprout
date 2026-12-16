from importlib import import_module

import pytest
from fastapi import HTTPException

from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)

from .fixtures import (
    ConfigurableMissingError,
    CustomHTTPError,
    MissingHTTPError,
    MissingItemError,
)


def test_invalid_constructor_source_does_not_invent_a_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = import_module(
        "fastsprout.interfaces.rest.implementation.exception.constructor"
    )
    monkeypatch.setattr(
        module,
        "function_source",
        lambda function: "def __init__(self): super().__init__(",
    )

    def action() -> None:
        raise MissingItemError()

    assert declared_http_errors(action) == set()


def test_static_analysis_skips_overridden_exception_constructors() -> None:
    def action() -> None:
        raise CustomHTTPError(404)

    assert declared_http_errors(action) == set()


def test_static_analysis_skips_inheritance_that_changes_super_target() -> None:
    class Replacement(HTTPException):
        def __init__(self, status_code: int, detail: object = None) -> None:
            super().__init__(410, detail)

    class ChangedError(MissingHTTPError, Replacement):
        pass

    def action() -> None:
        raise ChangedError()

    assert ChangedError().status_code == 410
    assert declared_http_errors(action) == set()


def test_static_analysis_does_not_run_exception_allocation() -> None:
    calls: list[str] = []

    class DynamicError(HTTPException):
        def __new__(cls) -> "DynamicError":
            calls.append("called")
            return super().__new__(cls)

        def __init__(self) -> None:
            super().__init__(404)

    def action() -> None:
        raise DynamicError()

    assert declared_http_errors(action) == set()
    assert calls == []


def test_static_analysis_skips_constructor_that_changes_status() -> None:
    class DynamicError(HTTPException):
        def __init__(self) -> None:
            super().__init__(404)
            self.status_code = 409

    def action() -> None:
        raise DynamicError()

    assert declared_http_errors(action) == set()


def test_static_analysis_does_not_call_shadowed_super(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def replacement() -> None:
        calls.append("called")

    monkeypatch.setitem(
        MissingHTTPError.__init__.__globals__, "super", replacement
    )

    def action() -> None:
        raise MissingHTTPError()

    assert declared_http_errors(action) == set()
    assert calls == []


def test_static_analysis_skips_constructor_from_different_class() -> None:
    class BorrowedError(HTTPException):
        pass

    type.__setattr__(BorrowedError, "__init__", MissingHTTPError.__init__)

    def action() -> None:
        raise BorrowedError()

    assert declared_http_errors(action) == set()


def test_static_analysis_accepts_documented_constructor() -> None:
    class DocumentedError(HTTPException):
        def __init__(self) -> None:
            """Use a fixed status."""
            super().__init__(404)

    def action() -> None:
        raise DocumentedError()

    assert declared_http_errors(action) == {404}


def test_static_analysis_uses_loaded_optional_constructor_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class ConfigurableError(HTTPException):
        def __init__(self, code: int = 404) -> None:
            super().__init__(code)

    def action() -> None:
        raise ConfigurableError()

    assert declared_http_errors(action) == {404}
    monkeypatch.setattr(ConfigurableError.__init__, "__defaults__", (410,))
    assert declared_http_errors(action) == {410}


def test_static_analysis_uses_keyword_only_default_for_bare_raise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class ConfigurableError(HTTPException):
        def __init__(self, *, code: int = 404) -> None:
            super().__init__(status_code=code)

    def action() -> None:
        raise ConfigurableError

    assert declared_http_errors(action) == {404}
    monkeypatch.setattr(ConfigurableError.__init__, "__kwdefaults__", None)
    assert declared_http_errors(action) == set()


def test_static_analysis_does_not_read_custom_default_mapping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class DynamicDefaults(dict[str, object]):
        def __contains__(self, key: object) -> bool:
            raise AssertionError("Static analysis must not call this method")

    def action() -> None:
        raise ConfigurableMissingError()

    monkeypatch.setattr(
        ConfigurableMissingError.__init__,
        "__kwdefaults__",
        DynamicDefaults(code=404),
    )
    assert declared_http_errors(action) == set()


def test_static_analysis_does_not_inspect_dynamic_status_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class DynamicStatus:
        def __getattribute__(self, name: str) -> object:
            raise AssertionError("Static analysis must not read its attributes")

    def action() -> None:
        raise ConfigurableMissingError()

    monkeypatch.setattr(
        ConfigurableMissingError.__init__,
        "__kwdefaults__",
        {"code": DynamicStatus()},
    )
    assert declared_http_errors(action) == set()
