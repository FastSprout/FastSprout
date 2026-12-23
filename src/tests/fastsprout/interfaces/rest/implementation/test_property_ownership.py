"""REST cannot expose another module's group through a property."""

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class Settings(BaseSettings):
    label: str = "default"


class PriceSchema(BaseSchema):
    label: str


@rest
class PricesService:
    @rest.query
    async def price(self, settings: Settings = Depends()) -> PriceSchema:
        return PriceSchema(label=settings.label)


class Catalog(Facade):
    def __init__(self) -> None:
        self.storage = PricesService()

    @property
    def prices(self) -> PricesService:
        return self.storage


async def test_rest_rejects_property_reexport_of_a_public_group() -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:

        class Reexport(Facade):
            @property
            def prices(self) -> PricesService:
                return catalog.storage

        api = Rest()
        api.include(Module(Reexport, Settings(label="consumer")))
        with pytest.raises(FastSproutError, match=r"Reexport\.prices.*owned"):
            async with TestRest(api.asgi(Boot(api))):
                pytest.fail("A foreign service was exposed through REST")

        assert (await catalog.prices.price()).label == "catalog"
