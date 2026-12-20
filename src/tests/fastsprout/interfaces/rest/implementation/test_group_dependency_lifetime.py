"""Keep nested service dependencies inside their action."""

import sys
from collections.abc import AsyncIterator

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.parametrize("via_rest", [False, True])
@pytest.mark.parametrize("fail_inner", [False, True])
async def test_nested_field_closes_before_outer_continues(  # noqa: C901
    via_rest: bool, fail_inner: bool
) -> None:
    events: list[str] = []
    errors: list[BaseException] = []
    failure = FastSproutError("inner failed")

    async def audit_dependency() -> AsyncIterator[int]:
        name = len(events)
        events.append(f"open:{name}")
        try:
            yield name
        except FastSproutError as error:
            errors.append(error)
            raise
        finally:
            events.append(f"close:{name}")

    class ValueSchema(BaseSchema):
        value: int

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def inner(self) -> ValueSchema:
            events.append(f"inner:{self.audit}")
            if fail_inner:
                raise failure
            return ValueSchema(value=self.audit)

        @rest.query
        async def outer(self) -> ValueSchema:
            try:
                await self.inner()
            except FastSproutError as error:
                assert error is failure
            events.append(f"outer:{self.audit}")
            return ValueSchema(value=self.audit)

    class Catalog(Facade):
        prices: PricesService

    module = Module(Catalog)
    api = Rest()
    api.include(module)
    if via_rest:
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get("/api/catalog/v0/prices/outer")
            assert response.json() == {"value": 0}
    else:
        async with module as catalog:
            assert (await catalog.prices.outer()).value == 0

    assert errors == ([failure] if fail_inner else [])
    assert events == [
        "open:0",
        "open:1",
        "inner:1",
        "close:1",
        "outer:0",
        "close:0",
    ]


async def test_nested_parameter_and_field_share_the_same_resource() -> None:
    events: list[str] = []

    async def audit_dependency() -> AsyncIterator[int]:
        value = len(events)
        events.append(f"open:{value}")
        try:
            yield value
        finally:
            events.append(f"close:{value}")

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @action
        async def inner(self, value: int = Depends(audit_dependency)) -> int:
            assert value == self.audit
            return value

        @action
        async def outer(self) -> int:
            value = await self.inner()
            events.append("outer")
            return value

    assert await PricesService().outer() == 1
    assert events == ["open:0", "open:1", "close:1", "outer", "close:0"]


async def test_nested_returned_iterator_keeps_its_resource_open() -> None:
    async def audit_dependency() -> AsyncIterator[list[str]]:
        value = ["open"]
        try:
            yield value
        finally:
            value.clear()

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @action
        async def inner(self) -> AsyncIterator[str]:
            value = self.audit

            async def stream() -> AsyncIterator[str]:
                yield value[0]

            return stream()

        @action
        async def outer(self) -> list[str]:
            return [item async for item in await self.inner()]

    assert await PricesService().outer() == ["open"]


async def test_returned_iterator_resource_receives_outer_error() -> None:
    failure = FastSproutError("outer failed")
    errors: list[BaseException | None] = []

    async def audit_dependency() -> AsyncIterator[None]:
        try:
            yield
        finally:
            errors.append(sys.exception())

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @action
        async def inner(self) -> AsyncIterator[str]:
            async def stream() -> AsyncIterator[str]:
                yield "value"

            return stream()

        @action
        async def outer(self) -> None:
            await self.inner()
            raise failure

    with pytest.raises(FastSproutError) as caught:
        await PricesService().outer()

    assert caught.value is failure
    assert errors == [failure, failure]
