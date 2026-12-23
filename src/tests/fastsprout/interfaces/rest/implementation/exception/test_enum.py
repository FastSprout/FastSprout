from collections.abc import Awaitable, Callable
from enum import Enum, IntEnum
from http import HTTPStatus

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)
from fastsprout.modular import Facade, Module


class ErrorStatus(IntEnum):
    MISSING = 404


@pytest.mark.asyncio
async def test_openapi_documents_http_status_value() -> None:
    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(HTTPStatus.NOT_FOUND.value)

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
    assert "404" in schema["paths"]["/item"]["get"]["responses"]
    assert response.status_code == 404


def test_enum_value_does_not_execute_custom_access() -> None:
    class Status(IntEnum):
        MISSING = 404

        def __getattribute__(self, name: str) -> object:
            if name == "value":
                raise AssertionError("must not execute")
            return super().__getattribute__(name)

    def item() -> None:
        raise HTTPException(Status.MISSING.value)

    assert declared_http_errors(item) == set()


def test_enum_value_does_not_execute_custom_property() -> None:
    class Status(IntEnum):
        MISSING = 404

        @property
        def value(self) -> int:
            raise AssertionError("must not execute")

    def item() -> None:
        raise HTTPException(Status.MISSING.value)

    assert declared_http_errors(item) == set()


def test_enum_other_attributes_are_not_evaluated() -> None:
    def item() -> None:
        raise HTTPException(ErrorStatus.MISSING.name)  # pyright: ignore[reportArgumentType]

    assert declared_http_errors(item) == set()


@pytest.mark.asyncio
async def test_openapi_documents_custom_integer_enum_without_calling_action() -> (
    None
):
    calls: list[str] = []

    @rest.query
    async def exposed_item() -> str:
        calls.append("called")
        raise HTTPException(ErrorStatus.MISSING)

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
    assert "404" in schema["paths"]["/item"]["get"]["responses"]
    assert response.status_code == 404


def test_enum_conversion_is_not_executed_during_analysis() -> None:
    class Status(IntEnum):
        MISSING = 404

        def __int__(self) -> int:
            raise AssertionError("must not execute")

    def item() -> None:
        raise HTTPException(Status.MISSING)

    assert declared_http_errors(item) == {404}


def test_non_integer_enum_is_not_documented_as_status() -> None:
    class Status(Enum):
        MISSING = "404"

    def item() -> None:
        raise HTTPException(Status.MISSING)  # pyright: ignore[reportArgumentType]

    assert declared_http_errors(item) == set()


@pytest.mark.asyncio
async def test_openapi_documents_inherited_class_status_constant() -> None:
    class BaseStatus:
        MISSING = 404

    class Status(BaseStatus):
        pass

    @rest.query
    async def exposed_item() -> str:
        raise HTTPException(Status.MISSING)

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


def test_class_status_descriptor_is_not_executed() -> None:
    class Descriptor:
        def __get__(self, instance: object, owner: object) -> int:
            raise AssertionError("must not execute")

    class Status:
        MISSING = Descriptor()

    def item() -> None:
        raise HTTPException(Status.MISSING)

    assert declared_http_errors(item) == set()
