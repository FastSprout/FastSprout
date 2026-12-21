"""Expose only service actions declared for REST."""

from fastsprout.actions import Service, action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import BaseSettings, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    price: int = 12


class PriceSchema(BaseSchema):
    amount: int


class PricesService(Service):
    @rest.query
    async def retail(
        self, settings: CatalogSettings = Depends()
    ) -> PriceSchema:
        return PriceSchema(amount=settings.price)

    @action
    async def internal(self) -> PriceSchema:
        return PriceSchema(amount=99)


async def test_rest_exposes_only_selected_service_actions() -> None:
    # given
    api = Rest()
    api.include(Module.from_namespace(__name__, CatalogSettings(price=24)))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        base = "/api/test-selected-actions/v0"
        selected = await client.get(f"{base}/prices/retail")
        hidden = await client.get(f"{base}/prices/internal")
        paths = (await client.get(f"{base}/openapi.json")).json()["paths"]
    direct = await PricesService().internal()

    # then
    assert selected.status_code == 200
    assert selected.json() == {"amount": 24}
    assert hidden.status_code == 404
    assert set(paths) == {"/prices/retail"}
    assert direct.amount == 99
