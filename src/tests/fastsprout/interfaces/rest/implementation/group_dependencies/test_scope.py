"""Keep request-dependent service fields local to each action."""

import asyncio
from collections.abc import AsyncIterator

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Request, Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.parametrize("use_cache", [True, False])
async def test_nested_request_fields_have_independent_lifetimes(
    use_cache: bool,
) -> None:
    # given
    events: list[str] = []
    requests: list[Request] = []
    scopes: list[object] = []

    async def upstream(request: Request) -> AsyncIterator[str]:
        requests.append(request)
        scopes.append(request.scope)
        value = f"{request.headers['x-request-id']}-{len(requests)}"
        events.append(f"open:{value}")
        try:
            yield value
        finally:
            events.append(f"close:{value}")

    async def audit_dependency(
        value: str = Depends(upstream),
    ) -> AsyncIterator[str]:
        events.append(f"audit:{value}")
        try:
            yield value
        finally:
            events.append(f"release:{value}")

    class ValuesSchema(BaseSchema):
        values: list[str]

    @rest
    class PricesService:
        audit = Depends(audit_dependency, use_cache=use_cache)

        @rest.query
        async def inner(self) -> ValuesSchema:
            return ValuesSchema(values=[self.audit])

        @rest.query
        async def outer(self) -> ValuesSchema:
            before = self.audit
            inner = await self.inner()
            events.append("outer-resumed")
            return ValuesSchema(values=[before, *inner.values, self.audit])

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer", headers={"x-request-id": "a"}
        )

    # then
    assert response.json() == {"values": ["a-1", "a-2", "a-1"]}
    assert requests[0] is requests[1]
    assert scopes[0] is scopes[1]
    assert events == [
        "open:a-1",
        "audit:a-1",
        "open:a-2",
        "audit:a-2",
        "release:a-2",
        "close:a-2",
        "outer-resumed",
        "release:a-1",
        "close:a-1",
    ]


async def test_request_field_and_action_parameter_share_cached_value() -> None:
    # given
    events: list[str] = []

    async def audit_dependency(request: Request) -> AsyncIterator[str]:
        value = f"{request.headers['x-request-id']}-{len(events)}"
        events.append(f"open:{value}")
        try:
            yield value
        finally:
            events.append(f"close:{value}")

    class ValuesSchema(BaseSchema):
        values: list[str]

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def inner(
            self, value: str = Depends(audit_dependency)
        ) -> ValuesSchema:
            return ValuesSchema(values=[value, self.audit])

        @rest.query
        async def outer(self) -> ValuesSchema:
            return await self.inner()

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer", headers={"x-request-id": "a"}
        )

    # then
    assert response.json() == {"values": ["a-1", "a-1"]}
    assert events == ["open:a-0", "open:a-1", "close:a-1", "close:a-0"]


async def test_concurrent_nested_request_fields_are_isolated() -> None:
    # given
    ready = asyncio.Event()
    count = 0

    async def audit_dependency(request: Request) -> str:
        nonlocal count
        count += 1
        return f"{request.headers['x-request-id']}-{count}"

    class ValuesSchema(BaseSchema):
        values: list[str]

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def inner(self) -> ValuesSchema:
            value = self.audit
            if count == 3:
                ready.set()
            await ready.wait()
            return ValuesSchema(values=[value, self.audit])

        @rest.query
        async def outer(self) -> ValuesSchema:
            left, right = await asyncio.gather(self.inner(), self.inner())
            return ValuesSchema(
                values=[*left.values, *right.values, self.audit]
            )

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer", headers={"x-request-id": "a"}
        )

    # then
    assert response.json() == {"values": ["a-2", "a-2", "a-3", "a-3", "a-1"]}


async def test_nested_request_field_accepts_async_callable() -> None:
    # given
    class Audit:
        async def __call__(self, request: Request) -> str:
            return request.headers["x-request-id"]

    class ValueSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(Audit())

        @rest.query
        async def inner(self) -> ValueSchema:
            return ValueSchema(value=self.audit)

        @rest.query
        async def outer(self) -> ValueSchema:
            return await self.inner()

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer", headers={"x-request-id": "a"}
        )

    # then
    assert response.json() == {"value": "a"}


async def test_nested_request_fields_share_cached_dependency() -> None:
    # given
    calls: list[str] = []

    async def upstream(request: Request) -> str:
        value = f"{request.headers['x-request-id']}-{len(calls)}"
        calls.append(value)
        return value

    async def first(value: str = Depends(upstream)) -> str:
        return value

    class ValuesSchema(BaseSchema):
        values: list[str]

    @rest
    class PricesService:
        left = Depends(upstream)
        right = Depends(upstream)
        nested_left = Depends(first)
        nested_right = Depends(first)

        @rest.query
        async def inner(self) -> ValuesSchema:
            return ValuesSchema(
                values=[
                    self.left,
                    self.right,
                    self.nested_left,
                    self.nested_right,
                ]
            )

        @rest.query
        async def outer(self) -> ValuesSchema:
            return await self.inner()

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer", headers={"x-request-id": "a"}
        )

    # then
    assert response.json() == {"values": ["a-1", "a-1", "a-1", "a-1"]}
    assert calls == ["a-0", "a-1"]
