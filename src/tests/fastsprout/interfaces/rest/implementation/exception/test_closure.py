from collections.abc import Awaitable, Callable
from http import HTTPStatus
from types import ModuleType

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)
from fastsprout.modular import Facade, Module


def test_missing_callable_has_no_declared_http_errors() -> None:
    class NonCallable:
        @property
        def __wrapped__(self) -> None:
            raise AssertionError("must not execute")

    class Disabled:
        __call__ = NonCallable()

    assert declared_http_errors(None) == set()
    assert declared_http_errors(Disabled()) == set()


def test_unbound_captured_exception_is_ignored() -> None:
    error = HTTPException

    async def item() -> None:
        raise error(404)

    def clear() -> None:
        nonlocal error
        del error

    clear()
    assert declared_http_errors(item) == set()


def test_captured_handler_hides_caught_http_exception() -> None:
    caught = HTTPException

    async def item() -> None:
        try:
            raise HTTPException(404)
        except caught:
            pass

    assert declared_http_errors(item) == set()


def test_computed_status_is_not_executed() -> None:
    def item() -> None:
        raise HTTPException(400 + 4)

    assert declared_http_errors(item) == set()


def test_arbitrary_class_attribute_is_not_evaluated() -> None:
    class Dynamic(type):
        def __getattribute__(cls, name: str) -> object:
            if name == "missing":
                raise AssertionError("must not execute")
            return super().__getattribute__(name)

    class Codes(metaclass=Dynamic):
        missing = 404

    def item() -> None:
        raise HTTPException(Codes.missing)

    assert declared_http_errors(item) == set()


def test_static_analysis_does_not_read_dynamic_instance_attributes() -> None:
    class Dynamic:
        status: int

        def __getattribute__(self, name: str) -> object:
            raise AssertionError(f"Static analysis read {name}")

        def __call__(self) -> HTTPException:
            raise AssertionError("Static analysis called the instance")

    dynamic = Dynamic()

    def attribute() -> None:
        raise HTTPException(dynamic.status)

    def factory() -> None:
        raise dynamic()

    assert declared_http_errors(attribute) == set()
    assert declared_http_errors(factory) == set()


def test_static_analysis_leaves_lazy_module_attributes_unresolved() -> None:
    class LazyModule(ModuleType):
        status: int

        def __getattribute__(self, name: str) -> object:
            raise AssertionError(f"Static analysis initialized {name}")

    lazy = LazyModule("lazy_status_module")

    def item() -> None:
        raise HTTPException(lazy.status)

    assert declared_http_errors(item) == set()


@pytest.mark.asyncio
async def test_openapi_documents_captured_http_exception_and_status() -> None:
    error = HTTPException
    code = HTTPStatus.NOT_FOUND
    calls: list[bool] = []

    @rest.query
    async def exposed_item() -> str:
        calls.append(True)
        raise error(code, detail="missing")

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
        assert calls == []
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404
    assert "404" in schema["paths"]["/item"]["get"]["responses"]


@pytest.mark.asyncio
async def test_openapi_documents_http_exception_redirect_without_execution() -> (
    None
):
    calls: list[bool] = []

    @rest.query
    async def exposed_item() -> str:
        calls.append(True)
        raise HTTPException(307, headers={"Location": "/other"})

    @rest.query
    async def exposed_created() -> str:
        calls.append(True)
        raise HTTPException(201)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

        created: Callable[..., Awaitable[str]] = exposed_created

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
        assert calls == []
        response = await client.get("/api/public/v0/item")
        created = await client.get("/api/public/v0/created")

    assert response.status_code == 307
    assert response.headers["location"] == "/other"
    assert created.status_code == 201
    assert (
        schema["paths"]["/item"]["get"]["responses"]["307"]["description"]
        == "Temporary Redirect"
    )
    assert (
        schema["paths"]["/created"]["get"]["responses"]["201"]["description"]
        == "Created"
    )
