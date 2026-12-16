from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Form, Path
from httpx import ASGITransport, AsyncClient
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_generated_path_respects_fastapi_alias() -> None:
    # given
    @rest.query
    async def exposed_item(item_id: Annotated[int, Path(alias="id")]) -> int:
        return item_id

    @rest.query
    async def exposed_product(product_id: int = Path(alias="id")) -> int:
        return product_id

    @rest.get("/explicit/{id}")
    async def exposed_explicit(
        item_id: Annotated[int, Path(alias="id")],
    ) -> int:
        return item_id

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

        product: Callable[..., Awaitable[int]] = exposed_product

        explicit: Callable[..., Awaitable[int]] = exposed_explicit

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item/42")
        product = await client.get("/api/public/v0/product/43")
        explicit = await client.get("/api/public/v0/explicit/44")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert response.status_code == 200
    assert response.json() == 42
    assert product.status_code == 200
    assert product.json() == 43
    assert explicit.status_code == 200
    assert explicit.json() == 44
    assert "/item/{id}" in schema["paths"]


def checked_form_count(value: int) -> int:
    if value > 5:
        raise ValueError("Too many items")
    return value


@pytest.mark.asyncio
@pytest.mark.parametrize("alias", ["itemCount", "countValue", "count"])
async def test_patch_form_error_uses_selected_validation_alias(
    alias: str,
) -> None:
    class Item(BaseModel):
        model_config = ConfigDict(validate_by_name=True)
        count: int = Field(
            validation_alias=AliasChoices("itemCount", "countValue")
        )

        @field_validator("count")
        @classmethod
        def limit_count(cls, value: int) -> int:
            return checked_form_count(value)

    @rest
    class ItemsService:
        @rest.query
        async def read(self, item_id: int) -> Item:
            return Item(count=1)

        @rest.patch("/items/{item_id}")
        async def update(
            self, item_id: int, item: Annotated[Item, Form()]
        ) -> Item:
            return item

    class PublicItems(Facade):
        items: ItemsService

        def __init__(self) -> None:
            self.items = ItemsService()

    api = Rest()
    api.include(Module(PublicItems))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        patch = await client.patch(
            "/api/public-items/v0/items/1", data={alias: "9"}
        )

    assert patch.status_code == 422
    assert patch.json()["detail"][0]["loc"][-1] == alias
