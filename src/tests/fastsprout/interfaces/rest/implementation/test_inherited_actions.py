import builtins
import inspect
from collections.abc import AsyncIterator
from typing import Annotated

import pytest
from fastapi import Depends, HTTPException
from httpx import ASGITransport, AsyncClient

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class ItemSchema(BaseSchema):
    value: int


@pytest.mark.asyncio
async def test_subclass_rest_options_preserve_parent_defaults() -> None:
    # given
    async def require_access(allowed: bool = False) -> None:
        if not allowed:
            raise HTTPException(403)

    @rest(
        dependencies=[Depends(require_access)],
        tags=["catalog"],
        summary="Base catalog",
        status_code="HTTP_201_CREATED",
    )
    class BaseCatalogService:
        @action
        async def items(self) -> list[ItemSchema]:
            return [ItemSchema(value=1), ItemSchema(value=2)]

    @rest(status_code="HTTP_202_ACCEPTED")
    class SecondaryDefaultsService:
        pass

    @rest(summary="Child catalog")
    class CatalogService(BaseCatalogService, SecondaryDefaultsService):
        pass

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    api = Rest()
    api.include(Module(Public))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        denied = await client.post("/api/public/v0/catalog")
        allowed = await client.post("/api/public/v0/catalog?allowed=true")
        schema = await client.get("/api/public/v0/openapi.json")

    # then
    assert denied.status_code == 403
    assert allowed.status_code == 201
    assert allowed.json() == [{"value": 1}, {"value": 2}]
    operation = schema.json()["paths"]["/catalog"]["post"]
    assert operation["tags"] == ["catalog"]
    assert operation["summary"] == "Child catalog"
    assert "201" in operation["responses"]


@pytest.mark.asyncio
async def test_sync_service_exposes_inherited_method() -> None:
    # given
    class BaseCatalog:
        def list(self) -> builtins.list[ItemSchema]:
            return [ItemSchema(value=1), ItemSchema(value=2)]

    original = BaseCatalog.list

    @rest
    # pylint: disable-next=missing-action-decorator
    class CatalogService(BaseCatalog):
        pass

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        result = await client.post("/api/public/v0/catalog")

    # then
    assert BaseCatalog.list is original
    assert inspect.unwrap(CatalogService.list) is original
    assert result.status_code == 200
    assert result.json() == [{"value": 1}, {"value": 2}]


@pytest.mark.asyncio
async def test_service_exposes_inherited_async_method() -> None:
    # given
    evaluated: list[str] = []

    def metadata() -> str:
        evaluated.append("return annotation")
        return "items"

    class BaseCatalog:
        async def list(
            self,
        ) -> Annotated[builtins.list[ItemSchema], metadata()]:
            return [ItemSchema(value=1), ItemSchema(value=2)]

    original = BaseCatalog.list

    @rest
    # pylint: disable-next=missing-action-decorator
    class CatalogService(BaseCatalog):
        pass

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        result = await client.post("/api/public/v0/catalog")

    # then
    assert BaseCatalog.list is original
    assert inspect.unwrap(CatalogService.list) is original
    assert evaluated == ["return annotation"]
    assert result.status_code == 200
    assert result.json() == [{"value": 1}, {"value": 2}]


@pytest.mark.asyncio
async def test_service_exposes_inherited_async_generator() -> None:
    # given
    class BaseCatalog:
        async def list(self) -> AsyncIterator[ItemSchema]:
            yield ItemSchema(value=1)
            yield ItemSchema(value=2)

    original = BaseCatalog.list

    @rest
    # pylint: disable-next=missing-action-decorator
    class CatalogService(BaseCatalog):
        pass

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        result = await client.post("/api/public/v0/catalog")

    # then
    assert BaseCatalog.list is original
    assert result.status_code == 200
    assert result.content == b'{"value":1}\n{"value":2}\n'
