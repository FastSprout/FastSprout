from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class ItemSchema(BaseSchema):
    value: int


@rest
class CatalogService:
    # Exercise late annotation resolution for implicitly exposed actions.
    # pylint: disable-next=missing-action-decorator
    def list(self) -> list[ItemSchema]:
        return [ItemSchema(value=1), ItemSchema(value=2)]


class Public(Facade):
    catalog: CatalogService

    def __init__(self) -> None:
        self.catalog = CatalogService()


@pytest.mark.asyncio
async def test_service_list_with_postponed_annotations() -> None:
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.post("/api/public/v0/catalog")
    assert response.status_code == 200
    assert response.json() == [{"value": 1}, {"value": 2}]
