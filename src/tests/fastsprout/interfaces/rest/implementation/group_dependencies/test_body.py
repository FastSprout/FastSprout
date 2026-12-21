"""Keep parsed request bodies available to nested field dependencies."""

from collections.abc import AsyncIterator, Callable
from typing import Annotated, TypedDict

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Form, Request, Rest, rest
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class RequestPayload(TypedDict, total=False):
    data: dict[str, str]
    json: dict[str, str]


@pytest.mark.parametrize("form", [True, False])
async def test_nested_request_field_reads_original_body(form: bool) -> None:
    # given
    calls: list[str] = []

    class InputSchema(BaseSchema):
        name: str

    class ValuesSchema(BaseSchema):
        values: list[str]

    async def body_provider(
        request: Request, body: InputSchema
    ) -> AsyncIterator[str]:
        value = f"{body.name}-{request.headers['x-token']}-{len(calls)}"
        calls.append(value)
        yield value

    async def form_provider(
        request: Request, name: Annotated[str, Form()]
    ) -> AsyncIterator[str]:
        value = f"{name}-{request.headers['x-token']}-{len(calls)}"
        calls.append(value)
        yield value

    providers: dict[bool, Callable[..., AsyncIterator[str]]] = {
        True: form_provider,
        False: body_provider,
    }

    @rest
    class PricesService:
        field = Depends(providers[form])

        @rest.post()
        async def inner(self) -> ValuesSchema:
            return ValuesSchema(values=[self.field])

        @rest.post()
        async def outer(self) -> ValuesSchema:
            before = self.field
            inner = await self.inner()
            return ValuesSchema(values=[before, *inner.values])

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        payload: dict[bool, RequestPayload] = {
            True: {"data": {"name": "x"}},
            False: {"json": {"name": "x"}},
        }
        response = await client.post(
            "/api/catalog/v0/prices/outer",
            headers={"x-token": "a"},
            **payload[form],
        )

    # then
    assert response.json() == {"values": ["x-a-0", "x-a-1"]}


async def test_nested_request_field_uses_module_settings() -> None:
    # given
    class CatalogSettings(BaseSettings):
        value: str = "default"

    async def audit(
        request: Request, settings: CatalogSettings = Depends()
    ) -> AsyncIterator[str]:
        yield f"{request.headers['x-token']}-{settings.value}"

    class ValueSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        field = Depends(audit)

        @rest.query
        async def inner(self) -> ValueSchema:
            return ValueSchema(value=self.field)

        @rest.query
        async def outer(self) -> ValueSchema:
            return await self.inner()

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog, CatalogSettings(value="configured")))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer", headers={"x-token": "a"}
        )

    # then
    assert response.json() == {"value": "a-configured"}
