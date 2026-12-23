import inspect
from collections.abc import Awaitable, Callable

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)
from fastsprout.modular import Facade, Module

from .fixtures import (
    ConfigurableMissingError,
    DomainHTTPError,
    MissingItemError,
)


class MissingHTTPError(HTTPException):
    def __init__(self) -> None:
        super().__init__(404, "Missing")


@pytest.mark.asyncio
@pytest.mark.parametrize("keyword", [False, True])
async def test_openapi_uses_explicit_forwarded_status(keyword: bool) -> None:
    class ConfigurableError(HTTPException):
        def __init__(self, code: int = 404, *, detail: str = "Missing") -> None:
            super().__init__(code, detail)

    @rest.query
    async def exposed_item() -> None:
        if keyword:
            raise ConfigurableError(code=410, detail="Retired")
        raise ConfigurableError(410)

    class Public(Facade):
        item: Callable[..., Awaitable[None]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert response.status_code == 410
    statuses = schema["paths"]["/item"]["get"]["responses"]
    assert "410" in statuses
    assert "404" not in statuses


def test_static_analysis_skips_variadic_constructor() -> None:
    class DynamicError(HTTPException):
        def __init__(self, *values: int) -> None:
            super().__init__(next(iter(values), 404))

    def action() -> None:
        raise DynamicError()

    assert declared_http_errors(action) == set()


def test_static_analysis_uses_explicit_positional_only_status() -> None:
    class ConfigurableError(HTTPException):
        def __init__(self, code: int, /) -> None:
            super().__init__(code)

    def action() -> None:
        raise ConfigurableError(410)

    assert declared_http_errors(action) == {410}


def test_static_analysis_does_not_guess_at_expanded_arguments() -> None:
    def action(values: dict[str, int]) -> None:
        raise ConfigurableMissingError(**values)

    assert declared_http_errors(action) == set()


def test_static_analysis_ignores_unrelated_detail_expression() -> None:
    class DynamicDetail:
        value: str

        def __getattribute__(self, name: str) -> object:
            raise AssertionError("Static analysis must not read its attributes")

    class ConfigurableError(HTTPException):
        def __init__(self, code: int, detail: str) -> None:
            super().__init__(code, detail)

    detail = DynamicDetail()

    def action() -> None:
        raise ConfigurableError(410, detail.value)

    assert declared_http_errors(action) == {410}


def test_static_analysis_skips_inconsistent_positional_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class ConfigurableError(HTTPException):
        def __init__(self, code: int = 404) -> None:
            super().__init__(code)

    def action() -> None:
        raise ConfigurableError()

    monkeypatch.setattr(
        ConfigurableError.__init__, "__defaults__", (400, 404, 410)
    )
    assert declared_http_errors(action) == set()


def test_static_analysis_never_calls_other_constructor_functions() -> None:
    calls: list[str] = []

    def initialize() -> None:
        calls.append("called")

    class DynamicError(HTTPException):
        def __init__(self) -> None:
            initialize()

    def action() -> None:
        raise DynamicError()

    assert declared_http_errors(action) == set()
    assert calls == []


def test_static_analysis_does_not_infer_status_from_super_alone() -> None:
    class DynamicError(HTTPException):
        def __init__(self) -> None:
            super()

    def action() -> None:
        raise DynamicError()

    assert declared_http_errors(action) == set()


def test_static_analysis_skips_constructor_wrapped_as_class(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        MissingHTTPError.__init__, "__wrapped__", HTTPException, raising=False
    )

    def action() -> None:
        raise MissingHTTPError()

    assert declared_http_errors(action) == set()


def test_static_analysis_handles_unavailable_constructor_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = inspect.getsource

    def getsource(value: object) -> str:
        if value is MissingHTTPError.__init__:
            raise OSError("source unavailable")
        return original(value)

    monkeypatch.setattr(inspect, "getsource", getsource)

    def action() -> None:
        raise MissingHTTPError()

    assert declared_http_errors(action) == set()


def test_static_analysis_handles_empty_class_closure() -> None:
    class DynamicError(HTTPException):
        def __init__(self) -> None:
            super().__init__(404)

    initializer = DynamicError.__init__
    assert initializer.__closure__ is not None
    index = initializer.__code__.co_freevars.index("__class__")
    del initializer.__closure__[index].cell_contents

    def action() -> None:
        raise DynamicError()

    assert declared_http_errors(action) == set()


def test_static_analysis_respects_handled_fixed_exception() -> None:
    def action() -> None:
        try:
            raise MissingHTTPError()
        except MissingHTTPError:
            pass

    assert declared_http_errors(action) == set()


@pytest.mark.asyncio
async def test_openapi_documents_http_exception_subclass() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise DomainHTTPError(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404
    assert "404" in schema["paths"]["/item"]["get"]["responses"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [MissingHTTPError, MissingItemError, ConfigurableMissingError]
)
@pytest.mark.parametrize("instantiate", [True, False])
async def test_openapi_documents_fixed_status_exception_constructor(
    error: type[MissingHTTPError] | type[ConfigurableMissingError],
    instantiate: bool,
) -> None:
    async def instance() -> str:
        raise error()

    async def bare() -> str:
        raise error

    class Public(Facade):
        item = rest.get("/item")(instance if instantiate else bare)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404
    assert "404" in schema["paths"]["/item"]["get"]["responses"]
