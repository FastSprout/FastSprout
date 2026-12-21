from collections.abc import AsyncIterator

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Context, Depends
from fastsprout.interfaces.rest import Rest, Security, rest
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class ContextSettings(BaseSettings):
    label: str = "default"


class RequestContextSchema(BaseSchema):
    label: str


@pytest.mark.asyncio
@pytest.mark.parametrize("native", [False, True])
async def test_route_authorization_shares_action_context(native: bool) -> None:
    # given
    events: list[tuple[str, int]] = []

    async def create(
        settings: ContextSettings = Depends(),
    ) -> AsyncIterator[RequestContextSchema]:
        value = RequestContextSchema(label=settings.label)
        events.append(("open", id(value)))
        try:
            yield value
        finally:
            events.append(("close", id(value)))

    context: RequestContextSchema = Context(create)

    async def authorize(value: RequestContextSchema = context) -> None:
        events.append(("auth", id(value)))

    dependency = Security(authorize) if native else Depends(authorize)

    @rest.get("/price", dependencies=[dependency])
    async def price(value: RequestContextSchema = context) -> str:
        events.append(("action", id(value)))
        return value.label

    class Catalog(Facade):
        value = price

    api = Rest()
    api.include(Module(Catalog, ContextSettings(label="module")))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/price")

    # then
    assert response.json() == "module"
    assert [event for event, _ in events] == ["open", "auth", "action", "close"]
    assert len({identity for _, identity in events}) == 1
