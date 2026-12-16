import pytest
from httpx import ASGITransport, AsyncClient

from fastsprout.actions import Action
from fastsprout.boot import Boot
from fastsprout.core import Schema, dataclass
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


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
