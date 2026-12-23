"""REST actions retain the receiver type of locally declared groups."""

from pydantic_settings import BaseSettings

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class Settings(BaseSettings):
    amount: int = 0


class PriceSchema(BaseSchema):
    amount: int


async def test_rest_resolves_local_receiver_without_losing_settings() -> None:
    @rest
    class PricesService:
        @rest.query
        async def price(
            this: "PricesService",  # noqa: N805
            settings: Settings = Depends(),
        ) -> PriceSchema:
            return PriceSchema(amount=settings.amount)

    class CatalogFacade(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(CatalogFacade, Settings(amount=12)))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/prices")
        assert response.json() == {"amount": 12}
