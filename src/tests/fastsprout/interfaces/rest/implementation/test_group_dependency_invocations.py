"""Resolve service dependencies across nested action invocations."""

from collections.abc import AsyncIterator, Iterator

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Request, Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


async def test_nested_sync_actions_run_dependency_for_each_action() -> None:
    # given
    events: list[str] = []

    def audit_dependency() -> int:
        value = len(events)
        events.append(f"audit:{value}")
        return value

    class PriceSchema(BaseSchema):
        value: int

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        def inner(self) -> PriceSchema:
            events.append(f"inner:{self.audit}")
            return PriceSchema(value=self.audit)

        @rest.query
        def outer(self) -> PriceSchema:
            events.append(f"outer:{self.audit}")
            return self.inner()

    class Catalog(Facade):
        prices: PricesService

    module = Module(Catalog)
    api = Rest()
    api.include(module)

    # when
    async with module as catalog:
        value = catalog.prices.outer()
    native_events = events.copy()
    events.clear()
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/prices/outer")

    # then
    assert value.value == 2
    assert response.json() == {"value": 2}
    assert (
        native_events == events == ["audit:0", "outer:0", "audit:2", "inner:2"]
    )


async def test_action_group_runs_field_without_rest() -> None:
    # given
    events: list[str] = []

    async def audit_dependency() -> AsyncIterator[str]:
        events.append("before")
        try:
            yield "value"
        finally:
            events.append("after")

    @action
    class PricesService:
        audit = Depends(audit_dependency)

        @action
        async def calculate(self) -> str:
            return self.audit

    # when
    value = await PricesService().calculate()

    # then
    assert value == "value"
    assert events == ["before", "after"]


async def test_nested_action_uses_request_dependency() -> None:
    # given
    async def request_id(request: Request) -> str:
        return request.headers["x-request-id"]

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(request_id)

        @rest.query
        async def inner(self) -> PriceSchema:
            return PriceSchema(value=self.audit)

        @rest.query
        async def outer(self) -> PriceSchema:
            return await self.inner()

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer", headers={"x-request-id": "abc"}
        )

    # then
    assert response.json() == {"value": "abc"}


async def test_sync_generator_shares_field_and_parameter_dependency() -> None:
    # given
    events: list[str] = []

    def audit_dependency() -> int:
        events.append("audit")
        return 2

    class PriceSchema(BaseSchema):
        value: int

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        def calculate(
            self, value: int = Depends(audit_dependency)
        ) -> Iterator[PriceSchema]:
            yield PriceSchema(value=value + self.audit)

    class Catalog(Facade):
        prices: PricesService

    module = Module(Catalog)
    api = Rest()
    api.include(module)

    # when
    async with module as catalog:
        values = list(catalog.prices.calculate())
    native_events = events.copy()
    events.clear()
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/prices")

    # then
    assert values[0].value == 4
    assert response.content == b'{"value":4}\n'
    assert native_events == events == ["audit"]


async def test_sync_action_field_keeps_outer_action_arguments() -> None:
    # given
    def audit_dependency() -> None:
        return None

    def label(key: str) -> str:
        return key

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        def calculate(self, value: str = Depends(label)) -> PriceSchema:
            return PriceSchema(value=value)

    service = PricesService()

    @action
    async def outer(key: str) -> PriceSchema:
        return service.calculate()

    # when
    value = await outer("shared")

    # then
    assert value.value == "shared"


async def test_async_action_field_keeps_outer_action_arguments() -> None:
    # given
    def audit_dependency(key: str) -> str:
        return key

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def calculate(self) -> PriceSchema:
            return PriceSchema(value=self.audit)

    service = PricesService()

    @action
    async def outer(key: str) -> PriceSchema:
        return await service.calculate()

    # when
    value = await outer("shared")

    # then
    assert value.value == "shared"


async def test_async_stream_field_keeps_outer_action_arguments() -> None:
    # given
    def audit_dependency(key: str) -> str:
        return key

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def calculate(self) -> AsyncIterator[PriceSchema]:
            yield PriceSchema(value=self.audit)

    service = PricesService()

    @action
    async def outer(key: str) -> list[PriceSchema]:
        return [value async for value in service.calculate()]

    # when
    values = await outer("shared")

    # then
    assert values[0].value == "shared"


async def test_returned_sync_stream_keeps_outer_action_arguments() -> None:
    # given
    def audit_dependency(key: str) -> str:
        return key

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        def calculate(self) -> Iterator[PriceSchema]:
            yield PriceSchema(value=self.audit)

    service = PricesService()

    @action
    async def outer(key: str) -> Iterator[PriceSchema]:
        return service.calculate()

    # when
    stream = await outer("shared")
    values = list(stream)

    # then
    assert values[0].value == "shared"
