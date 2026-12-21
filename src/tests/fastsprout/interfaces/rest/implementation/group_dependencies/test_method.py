from asyncio import gather
from collections.abc import AsyncIterator

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import HTTPException, Request, Rest, rest
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class ServiceSettings(BaseSettings):
    label: str


class ValueSchema(BaseSchema):
    value: str


async def request_method(request: Request) -> ValueSchema:
    return ValueSchema(value=request.method)


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["simple", "request"])
async def test_route_dependency_binds_service_method_per_module(
    path: str,
) -> None:
    # given
    events: list[tuple[str, str, int]] = []

    @rest
    class PricesService:
        @action
        async def authorize(
            self, settings: ServiceSettings = Depends()
        ) -> None:
            events.append(("auth", settings.label, id(self)))

        @action
        async def authorize_request(
            self,
            method: ValueSchema = Depends(request_method),
            settings: ServiceSettings = Depends(),
        ) -> None:
            events.append((method.value, settings.label, id(self)))

        @rest.get("/simple", dependencies=[Depends(authorize)])
        async def simple(
            self, settings: ServiceSettings = Depends()
        ) -> ValueSchema:
            events.append(("action", settings.label, id(self)))
            return ValueSchema(value=settings.label)

        @rest.get("/request", dependencies=[Depends(authorize_request)])
        async def request(
            self, settings: ServiceSettings = Depends()
        ) -> ValueSchema:
            events.append(("action", settings.label, id(self)))
            return ValueSchema(value=settings.label)

    class Catalog(Facade):
        prices: PricesService

    class Orders(Facade):
        prices: PricesService

    api = Rest()
    api.include(
        Module(Catalog, ServiceSettings(label="catalog")),
        Module(Orders, ServiceSettings(label="orders")),
    )

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        responses = await gather(
            client.get(f"/api/catalog/v0/{path}"),
            client.get(f"/api/orders/v0/{path}"),
        )

    # then
    assert [response.json() for response in responses] == [
        {"value": "catalog"},
        {"value": "orders"},
    ]
    action_ids = {
        label: identity
        for event, label, identity in events
        if event == "action"
    }
    authorization = {
        label: identity
        for event, label, identity in events
        if event != "action"
    }
    assert action_ids == authorization
    assert set(action_ids) == {"catalog", "orders"}
    assert len(set(action_ids.values())) == 2
    assert {event for event, _, _ in events} == {
        "action",
        "auth" if path == "simple" else "GET",
    }


@pytest.mark.asyncio
async def test_route_action_dependency_uses_settings_not_query_input() -> None:
    # given
    observed: list[str] = []

    @action
    async def authorize(settings: ServiceSettings = Depends()) -> None:
        observed.append(settings.label)

    @rest.get("/price", dependencies=[Depends(authorize)])
    async def price() -> ValueSchema:
        return ValueSchema(value="ok")

    class Catalog(Facade):
        value = price

    api = Rest()
    api.include(Module(Catalog, ServiceSettings(label="module")))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        first = await client.get("/api/catalog/v0/price")
        second = await client.get("/api/catalog/v0/price?label=attacker")
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert first.json() == second.json() == {"value": "ok"}
    assert observed == ["module", "module"]
    assert not schema["paths"]["/price"]["get"].get("parameters")


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [False, True])
async def test_method_dependency_closes_resource_after_response(
    fail: bool,
) -> None:
    # given
    events: list[str] = []

    async def resource(
        settings: ServiceSettings = Depends(),
    ) -> AsyncIterator[ValueSchema]:
        events.append(f"open:{settings.label}")
        try:
            yield ValueSchema(value=settings.label)
        finally:
            events.append(f"close:{settings.label}")

    @rest
    class PricesService:
        @action
        async def authorize(
            self, value: ValueSchema = Depends(resource)
        ) -> None:
            events.append(f"auth:{value.value}")

        @rest.get("/price", dependencies=[Depends(authorize)])
        async def price(self, fail: bool = False) -> ValueSchema:
            events.append("action")
            if fail:
                raise HTTPException(418)
            return ValueSchema(value="ok")

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog, ServiceSettings(label="module")))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/price", params={"fail": str(fail).lower()}
        )

    # then
    assert response.status_code == (418 if fail else 200)
    assert events == ["open:module", "auth:module", "action", "close:module"]
