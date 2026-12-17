"""The REST interface exposes a native service through Boot."""

from typing import Annotated

import pytest
from fastapi.testclient import TestClient
from pydantic import Field
from pydantic_settings import BaseSettings

from fastsprout.boot import Boot
from fastsprout.core import Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    multiplier: int = 12


@rest
class PricesService:
    @rest.query
    async def calculate(
        self,
        quantity: Annotated[int, Field(gt=0)],
        settings: Settings = Depends(),
    ) -> int:
        return quantity * settings.multiplier

    @rest.post()
    async def reset(self) -> str:
        return "reset"


class Catalog(Facade):
    prices: PricesService


def test_rest_exposes_service_with_module_settings() -> None:
    api = Rest(prefix="/custom")
    api.include(Module(Catalog, Settings(multiplier=20)))
    app = api.asgi(Boot(api))

    with TestClient(app) as client:
        assert client.get("/custom/catalog/v0/prices/2/calculate").json() == 40
        assert (
            client.get("/custom/catalog/v0/prices/0/calculate").status_code
            == 422
        )
        assert client.post("/custom/catalog/v0/prices/reset").json() == "reset"
        assert client.get("/custom/catalog/v0/docs").status_code == 200
        spec = client.get("/custom/catalog/v0/openapi.json").json()
        assert "/prices/{quantity}/calculate" in spec["paths"]
        assert "/prices/reset" in spec["paths"]


def test_nested_service_keeps_its_module_settings() -> None:
    # given
    @rest
    class ChildService:
        @rest.query
        async def calculate(
            self, quantity: int, settings: Settings = Depends()
        ) -> int:
            return quantity * settings.multiplier

    @rest
    class ParentService:
        child: ChildService

        def __init__(self) -> None:
            self.child = ChildService()

    class Nested(Facade):
        parent: ParentService

    api = Rest()
    api.include(Module(Nested, Settings(multiplier=9)))

    # when
    with TestClient(api.asgi(Boot(api))) as client:
        response = client.get(
            "/api/nested/v0/parent/child/calculate", params={"quantity": 3}
        )

    # then
    assert response.status_code == 200
    assert response.json() == 27


def test_application_restarts_without_duplicate_routes() -> None:
    # given
    api = Rest()
    api.include(Module(Catalog))
    app = api.asgi(Boot(api))

    # when
    responses: list[int] = []
    for _ in range(2):
        with TestClient(app) as client:
            responses.append(
                client.get("/api/catalog/v0/prices/2/calculate").status_code
            )

    # then
    assert responses == [200, 200]


def test_invalid_prefix_fails_before_start() -> None:
    # given / when / then
    with pytest.raises(FastSproutError, match="prefix must start"):
        Rest(prefix="invalid")


def test_module_namespaces_allow_the_same_service_routes() -> None:
    # given
    class AnotherCatalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog), Module(AnotherCatalog))

    # when
    with TestClient(api.asgi(Boot(api))) as client:
        catalog = client.get("/api/catalog/v0/prices/2/calculate")
        another = client.get("/api/another-catalog/v0/prices/2/calculate")

    # then
    assert catalog.json() == another.json() == 24


def test_positional_only_input_is_passed_to_the_native_action() -> None:
    # given
    @rest
    class ItemsService:
        @rest.query
        async def read(self, identifier: int, /) -> int:
            return identifier

    class Inventory(Facade):
        items: ItemsService

    api = Rest()
    api.include(Module(Inventory))

    # when
    with TestClient(api.asgi(Boot(api))) as client:
        response = client.get("/api/inventory/v0/items/23")

    # then
    assert response.status_code == 200
    assert response.json() == 23
