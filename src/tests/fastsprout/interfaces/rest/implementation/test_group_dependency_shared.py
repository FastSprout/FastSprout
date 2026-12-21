"""Share service dependencies between native and REST action calls."""

import asyncio
from collections.abc import AsyncIterator

import pytest
from fastapi import Request

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


async def test_dependency_field_runs_once_for_python_and_rest() -> None:
    # given
    events: list[str] = []

    async def audit_dependency() -> AsyncIterator[str]:
        events.append("before")
        try:
            yield "audit-value"
        finally:
            events.append("after")

    class PriceSchema(BaseSchema):
        price: int

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def calculate(self) -> PriceSchema:
            events.append(self.audit)
            return PriceSchema(price=12)

    class Catalog(Facade):
        prices: PricesService

    module = Module(Catalog)
    api = Rest()
    api.include(module)

    # when
    async with module as catalog:
        native = await catalog.prices.calculate()
    native_events = events.copy()
    events.clear()
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/prices")

    # then
    assert native.price == 12
    assert response.status_code == 200
    assert response.json() == {"price": 12}
    assert native_events == events == ["before", "audit-value", "after"]


async def test_request_dependency_field_is_available_once() -> None:
    # given
    events: list[str] = []

    async def request_id(request: Request) -> AsyncIterator[str]:
        events.append("before")
        try:
            yield request.headers["x-request-id"]
        finally:
            events.append("after")

    class PriceSchema(BaseSchema):
        request_id: str

    @rest
    class PricesService:
        audit = Depends(request_id)

        @rest.query
        async def calculate(self) -> PriceSchema:
            events.append(self.audit)
            return PriceSchema(request_id=self.audit)

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        response = await client.get(
            "/api/catalog/v0/prices", headers={"x-request-id": "abc"}
        )

        async def override() -> str:
            return "override"

        app.dependency_overrides[request_id] = override
        overridden = await client.get("/api/catalog/v0/prices")

    # then
    assert response.json() == {"requestId": "abc"}
    assert overridden.json() == {"requestId": "override"}
    assert events == ["before", "abc", "after", "override"]


async def test_dependency_field_closes_when_action_raises() -> None:
    # given
    events: list[str] = []

    async def audit_dependency() -> AsyncIterator[str]:
        events.append("before")
        try:
            yield "audit-value"
        finally:
            events.append("after")

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def calculate(self) -> BaseSchema:
            events.append(self.audit)
            raise ValueError("failed")

    class Catalog(Facade):
        prices: PricesService

    # when
    async with Module(Catalog) as catalog:
        with pytest.raises(ValueError, match="failed"):
            await catalog.prices.calculate()

    # then
    assert events == ["before", "audit-value", "after"]


async def test_sync_action_runs_dependency_field_without_reading_it() -> None:
    # given
    events: list[str] = []

    def audit_dependency() -> str:
        events.append("audit")
        return "value"

    class PriceSchema(BaseSchema):
        price: int

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        def calculate(self) -> PriceSchema:
            events.append("action")
            return PriceSchema(price=12)

    class Catalog(Facade):
        prices: PricesService

    # when
    async with Module(Catalog) as catalog:
        value = catalog.prices.calculate()

    # then
    assert value.price == 12
    assert events == ["audit", "action"]


async def test_nested_actions_each_run_the_service_dependency() -> None:
    # given
    events: list[str] = []

    async def audit_dependency() -> AsyncIterator[str]:
        value = str(len(events))
        events.append("before:" + value)
        try:
            yield value
        finally:
            events.append("after:" + value)

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def inner(self) -> PriceSchema:
            events.append("inner:" + self.audit)
            return PriceSchema(value=self.audit)

        @rest.query
        async def outer(self) -> PriceSchema:
            events.append("outer:" + self.audit)
            return await self.inner()

    class Catalog(Facade):
        prices: PricesService

    # when
    async with Module(Catalog) as catalog:
        value = await catalog.prices.outer()

    # then
    assert value.value == "2"
    assert events == [
        "before:0",
        "outer:0",
        "before:2",
        "inner:2",
        "after:2",
        "after:0",
    ]


async def test_dependency_field_uses_module_settings() -> None:
    # given
    class CatalogSettings(BaseSettings):
        rate: int = 3

    class PriceSchema(BaseSchema):
        price: int

    def configured_rate(settings: CatalogSettings = Depends()) -> int:
        return settings.rate

    @rest
    class PricesService:
        rate = Depends(configured_rate)

        @rest.query
        async def calculate(self) -> PriceSchema:
            return PriceSchema(price=self.rate)

    class Catalog(Facade):
        prices: PricesService

    module = Module(Catalog, CatalogSettings(rate=42))
    api = Rest()
    api.include(module)

    # when
    async with module as catalog:
        value = await catalog.prices.calculate()
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/prices")

    # then
    assert value.price == 42
    assert response.json() == {"price": 42}


async def test_concurrent_actions_keep_separate_field_values() -> None:
    # given
    counter = 0

    async def audit_dependency() -> int:
        nonlocal counter
        counter += 1
        return counter

    class PriceSchema(BaseSchema):
        value: int

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def calculate(self) -> PriceSchema:
            await asyncio.sleep(0)
            return PriceSchema(value=self.audit)

    class Catalog(Facade):
        prices: PricesService

    # when
    async with Module(Catalog) as catalog:
        first, second = await asyncio.gather(
            catalog.prices.calculate(), catalog.prices.calculate()
        )

    # then
    assert {first.value, second.value} == {1, 2}
