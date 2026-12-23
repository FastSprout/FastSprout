import pytest
from httpx import ASGITransport, AsyncClient
from pydantic_settings import BaseSettings

from fastsprout.actions import Action
from fastsprout.boot import Boot
from fastsprout.core import Depends, Schema, dataclass
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

PRIVATE_ACTION = "_action"


@dataclass(frozen=True, kw_only=True)
class Number(Schema):
    value: int


class Double(Action[Number, Number]):
    async def __call__(self, value: Number) -> Number:
        return Number(value=value.value * 2)


@rest
class CalculationsService:
    double = Double()


class Public(Facade):
    calculations: CalculationsService

    def __init__(self) -> None:
        self.calculations = CalculationsService()


@pytest.mark.asyncio
async def test_class_action_in_group_uses_its_native_contract() -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.post(
            "/api/public/v0/calculations", json={"value": 3}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert response.status_code == 200
    assert response.json() == {"value": 6}
    assert "/calculations" in schema["paths"]


async def test_structural_facade_property_action_uses_module_settings() -> None:
    # given
    class Settings(BaseSettings):
        factor: int = 1

    @rest.post("/multiply")
    class Multiply(Action[Number, Number]):
        async def __call__(
            self, value: Number, settings: Settings = Depends()
        ) -> Number:
            return Number(value=value.value * settings.factor)

    class Catalog:
        def __init__(self) -> None:
            setattr(self, PRIVATE_ACTION, Multiply())

        @property
        def multiply(self) -> Multiply:
            return getattr(self, PRIVATE_ACTION)

        @classmethod
        def __help__(cls) -> str:
            return "Catalog"

    api = Rest()
    api.include(Module(Catalog, Settings(factor=3)))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.post(
            "/api/catalog/v0/multiply", json={"value": 4}
        )

    # then
    assert response.status_code == 200
    assert response.json() == {"value": 12}
