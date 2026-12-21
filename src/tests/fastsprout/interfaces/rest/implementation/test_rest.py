from collections.abc import Awaitable, Callable, Iterable
from typing import Annotated

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel
from pydantic_settings import BaseSettings

from fastsprout.actions import Action, Service, action
from fastsprout.actions.action import FunctionAction
from fastsprout.boot import Boot
from fastsprout.core import Depends, Schema, dataclass
from fastsprout.interfaces.common import (
    BoundAction,
    ModuleSelection,
    Operation,
    operation,
)
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class PricingSettings(BaseSettings):
    rate: int


class QuoteRequest(BaseModel):
    quantity: int


@rest
class PricingService:
    @rest.post("/prices/{region}")
    async def quote(
        self,
        region: str,
        request: QuoteRequest,
        settings: Annotated[PricingSettings, Depends()],
    ) -> dict[str, int]:
        """Calculate a quote at the configured rate."""
        return {region: request.quantity * settings.rate}


@dataclass(frozen=True, kw_only=True)
class EchoPayload(Schema):
    value: int


@rest.post("/echo", status_code="HTTP_201_CREATED")
class Echo(Action[EchoPayload, EchoPayload]):
    async def __call__(
        self, request: EchoPayload, /, settings: PricingSettings = Depends()
    ) -> EchoPayload:
        return EchoPayload(value=request.value * settings.rate)


@rest.get("/health")
@action
async def exposed_health() -> bool:
    return True


@rest.delete("/echo", status_code="HTTP_204_NO_CONTENT")
async def exposed_clear_echo() -> None:
    return None


class CatalogFacade(Facade):
    echo: Echo

    def __init__(self, pricing: PricingService = Depends()) -> None:
        self.echo = Echo()
        self.hidden = pricing

    @property
    def pricing(self) -> PricingService:
        return self.hidden

    health: Callable[..., Awaitable[bool]] = exposed_health

    clear_echo: Callable[..., Awaitable[None]] = exposed_clear_echo


@rest.get("/health")
@action
async def other_health() -> bool:
    return False


class OtherFacade(Facade):
    health: Callable[..., Awaitable[bool]] = other_health


class ItemsService(Service):
    @operation(Operation.QUERY)
    @action
    async def lookup(
        self, item_id: int, settings: PricingSettings = Depends()
    ) -> int:
        return item_id * settings.rate


@rest
class OrdersService(Service):
    items: ItemsService = Depends()

    @rest.query
    async def lookup(self, order_id: int, limit: int = 1) -> int:
        return order_id * limit

    @rest.delete("/remove/{order_id}")
    async def cancel(self, order_id: int) -> int:
        return order_id

    @rest.post()
    async def submit(self, order_id: int) -> int:
        return order_id


@rest.query
async def exposed_availability(quantity: int) -> bool:
    return quantity > 0


@rest.get("/orders/all/lookup")
async def exposed_all_orders() -> bool:
    return True


class OrdersFacade(Facade):
    orders: OrdersService

    def __init__(self) -> None:
        self.orders = OrdersService()

    availability: Callable[..., Awaitable[bool]] = exposed_availability

    all_orders: Callable[..., Awaitable[bool]] = exposed_all_orders


catalog_module = Module(CatalogFacade)
other_module = Module(OtherFacade)
orders_module = Module(OrdersFacade)


class ActionCapture(ModuleSelection):
    result: tuple[bool, ...] = ()

    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        self.result = tuple(
            [
                bool(await bound.action())
                for bound in actions
                if isinstance(bound.action, FunctionAction)
            ]
        )


class TestRest:
    @pytest.mark.asyncio
    async def test_native_actions_are_exposed_with_http_validation(
        self,
    ) -> None:
        # given
        async def serve(app: FastAPI) -> None:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                # when
                quote = await client.post(
                    "/api/catalog/v0/prices/eu", json={"quantity": 3}
                )
                invalid = await client.post(
                    "/api/catalog/v0/prices/eu", json={}
                )
                health = await client.get("/api/catalog/v0/health")
                echo = await client.post(
                    "/api/catalog/v0/echo", json={"value": 7}
                )
                cleared = await client.delete("/api/catalog/v0/echo")
                private = await client.get("/api/catalog/v0/secret")
                schema = (
                    await client.get("/api/catalog/v0/openapi.json")
                ).json()

            # then
            assert quote.status_code == 200 and quote.json() == {"eu": 21}
            assert invalid.status_code == 422
            assert health.json() is True
            assert echo.status_code == 201 and echo.json() == {"value": 49}
            assert cleared.status_code == 204 and not cleared.content
            assert private.status_code == 404
            assert set(schema["paths"]) == {
                "/prices/{region}",
                "/health",
                "/echo",
            }
            quote_operation = schema["paths"]["/prices/{region}"]["post"]
            echo_routes = schema["paths"]["/echo"]
            assert "201" in echo_routes["post"]["responses"]
            assert "content" not in echo_routes["delete"]["responses"]["204"]
            assert (
                quote_operation["description"]
                == "Calculate a quote at the configured rate."
            )
            assert [
                param["name"] for param in quote_operation["parameters"]
            ] == ["region"]

        api = Rest(serve=serve)
        api.include(Module(CatalogFacade, PricingSettings(rate=7)))
        capture = ActionCapture()
        capture.include(Module(OtherFacade))

        # when
        await Boot(api, capture).run()

        # then
        assert capture.result == (False,)

    @pytest.mark.asyncio
    async def test_public_hierarchy_generates_routes_and_query_inputs(
        self,
    ) -> None:
        # given
        async def serve(app: FastAPI) -> None:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                # when
                lookup = await client.get(
                    "/api/orders/v0/orders/4/lookup", params={"limit": 2}
                )
                item = await client.get(
                    "/api/orders/v0/orders/items/lookup", params={"item-id": 3}
                )
                submit = await client.post("/api/orders/v0/orders/6/submit")
                cancel = await client.delete("/api/orders/v0/remove/4")
                available = await client.get("/api/orders/v0/availability/1")
                all_orders = await client.get(
                    "/api/orders/v0/orders/all/lookup"
                )
                schema = (
                    await client.get("/api/orders/v0/openapi.json")
                ).json()

            # then
            assert lookup.status_code == 200 and lookup.json() == 8
            assert item.status_code == 200 and item.json() == 21
            assert submit.status_code == 200 and submit.json() == 6
            assert cancel.status_code == 200 and cancel.json() == 4
            assert available.status_code == 200 and available.json() is True
            assert all_orders.status_code == 200 and all_orders.json() is True
            query = schema["paths"]["/orders/items/lookup"]["get"]["parameters"]
            assert [(param["name"], param["in"]) for param in query] == [
                ("item-id", "query"),
            ]
            assert set(schema["paths"]) == {
                "/orders/{order_id}/lookup",
                "/orders/items/lookup",
                "/orders/{order_id}/submit",
                "/remove/{order_id}",
                "/availability/{quantity}",
                "/orders/all/lookup",
            }

        api = Rest(serve=serve)
        module = Module(OrdersFacade, PricingSettings(rate=7))
        api.include(module)

        # when
        await Boot(api).run()

        # then
        assert api.modules[0] is module

    @pytest.mark.asyncio
    async def test_modules_can_expose_the_same_route_at_the_same_major(
        self,
    ) -> None:
        api = Rest()
        api.include(
            Module(CatalogFacade, PricingSettings(rate=7)), Module(OtherFacade)
        )
        app = api.asgi(Boot(api))
        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            catalog = await client.get("/api/catalog/v0/health")
            other = await client.get("/api/other/v0/health")
            unscoped = await client.get("/api/v0/health")

        assert catalog.json() is True
        assert other.json() is False
        assert unscoped.status_code == 404
