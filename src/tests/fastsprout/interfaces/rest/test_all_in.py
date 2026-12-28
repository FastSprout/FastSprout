"""Share request schemas and keep explicit route metadata."""

from typing import Annotated

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.common import all_in
from fastsprout.interfaces.common.implementation.contract import action_contract
from fastsprout.interfaces.rest import REST, Path, rest
from fastsprout.modular import Module
from fastsprout.modular.implementation.exposure import actions
from fastsprout.testing.interfaces import TestREST


class ItemSchema(BaseSchema):
    id: Annotated[int, Path(ge=1)]


@all_in
class ItemsService:
    @rest.get("/items/{id}")
    async def read(self, request: ItemSchema) -> ItemSchema:
        return request

    @action
    async def reset(self) -> ItemSchema:
        return ItemSchema(id=1)


async def test_shared_service_routes() -> None:
    api = REST()
    api.include(Module.from_namespace(__name__))
    async with TestREST(api.asgi(Boot(api))) as client:
        prefix = "/api/test-all-in/v0"
        assert (await client.get(prefix + "/items/2")).json() == {"id": 2}
        assert (await client.get(prefix + "/items/0")).status_code == 422
        assert (await client.post(prefix + "/items/reset")).json() == {"id": 1}
    read = next(item for item in actions(ItemsService()) if item.name == "read")
    assert (
        action_contract(read).signature.parameters["request"].annotation
        is ItemSchema
    )
