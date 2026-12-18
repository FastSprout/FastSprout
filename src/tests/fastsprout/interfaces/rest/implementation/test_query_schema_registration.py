"""Query schema registration across routes and dependencies."""

from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

from .test_query_schema_aliases import FilterSchema, ResultSchema


async def test_query_schema_in_a_native_dependency_uses_kebab_names() -> None:
    async def provide_filters(
        filters: Annotated[FilterSchema, Query()],
    ) -> FilterSchema:
        return filters

    @rest.query
    async def find_items(
        filters: Annotated[FilterSchema, Depends(provide_filters)],
    ) -> ResultSchema:
        return ResultSchema(
            price=filters.price_limit,
            tags=filters.product_tags,
            original_type=type(filters) is FilterSchema,
            raw_query="",
        )

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/find?price-limit=3&category=books"
        )
        invalid = await client.get(
            "/api/catalog/v0/find?price-limit=0&category=books"
        )
        spec = (await client.get("/api/catalog/v0/openapi.json")).json()

    assert response.status_code == 200, response.text
    assert response.json()["originalType"] is True
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"] == ["query", "price-limit"]
    params = spec["paths"]["/find"]["get"]["parameters"]
    assert params[0]["name"] == "price-limit"


async def test_query_schema_survives_native_dependency_overrides() -> None:
    async def provide_filters(
        filters: Annotated[FilterSchema, Query()],
    ) -> FilterSchema:
        return filters

    async def replace_filters(
        filters: Annotated[FilterSchema, Query()],
    ) -> FilterSchema:
        return filters

    async def unrelated() -> None:
        return None

    @rest.query
    async def find_items(
        filters: Annotated[FilterSchema, Depends(provide_filters)],
    ) -> ResultSchema:
        return ResultSchema(
            price=filters.price_limit,
            tags=filters.product_tags,
            original_type=type(filters) is FilterSchema,
            raw_query="",
        )

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items

    api = Rest()
    api.include(Module(Catalog))
    app = api.asgi(Boot(api))
    async with TestRest(app) as client:
        app.dependency_overrides[unrelated] = unrelated
        rebuilt = await client.get(
            "/api/catalog/v0/find?price-limit=3&category=books"
        )
        app.dependency_overrides[provide_filters] = replace_filters
        overridden = await client.get(
            "/api/catalog/v0/find?price-limit=4&category=books"
        )
        invalid = await client.get(
            "/api/catalog/v0/find?price-limit=0&category=books"
        )

    assert rebuilt.status_code == 200, rebuilt.text
    assert overridden.status_code == 200, overridden.text
    assert overridden.json()["price"] == 4
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"] == ["query", "price-limit"]


async def test_same_query_schema_can_be_used_by_multiple_routes() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[FilterSchema, Query()],
    ) -> ResultSchema:
        return ResultSchema(
            price=filters.price_limit,
            tags=[],
            original_type=type(filters) is FilterSchema,
            raw_query="",
        )

    @rest.query
    async def count_items(
        filters: Annotated[FilterSchema, Query()],
    ) -> ResultSchema:
        return ResultSchema(
            price=filters.price_limit,
            tags=[],
            original_type=type(filters) is FilterSchema,
            raw_query="",
        )

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items
        count: Callable[..., Awaitable[ResultSchema]] = count_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        spec = (await client.get("/api/catalog/v0/openapi.json")).json()
        for path in ("find", "count"):
            response = await client.get(
                f"/api/catalog/v0/{path}?price-limit=3&category=books"
            )
            assert response.status_code == 200, response.text
            assert response.json()["originalType"] is True
            parameters = spec["paths"][f"/{path}"]["get"]["parameters"]
            assert parameters[0]["name"] == "price-limit"


def test_query_schema_in_websocket() -> None:
    @rest.websocket("/chat")
    async def chat_action(
        websocket: WebSocket, filters: Annotated[FilterSchema, Query()]
    ) -> None:
        await websocket.accept()
        await websocket.send_json(
            {
                "price": filters.price_limit,
                "original": type(filters) is FilterSchema,
            }
        )
        await websocket.close()

    class Catalog(Facade):
        chat: Callable[..., Awaitable[None]] = chat_action

    api = Rest()
    api.include(Module(Catalog))
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect(
            "/api/catalog/v0/chat?price-limit=3&category=books"
        ) as websocket:
            assert websocket.receive_json() == {"price": 3, "original": True}
        with pytest.raises(WebSocketDisconnect) as error:
            with client.websocket_connect(
                "/api/catalog/v0/chat?price-limit=0&category=books"
            ):
                pass
        assert error.value.reason[0]["loc"] == ["query", "price-limit"]


def test_query_dependency_factory_is_not_called_during_registration() -> None:
    calls: list[str] = []

    def default_filters() -> FilterSchema:
        calls.append("called")
        return FilterSchema(price_limit=3, category="books")

    async def provide_filters(
        filters: Annotated[
            FilterSchema, Query(default_factory=default_filters)
        ],
    ) -> FilterSchema:
        return filters

    @rest.query
    async def find_items(
        filters: Annotated[FilterSchema, Depends(provide_filters)],
    ) -> ResultSchema:
        return ResultSchema(
            price=filters.price_limit,
            tags=filters.product_tags,
            original_type=type(filters) is FilterSchema,
            raw_query="",
        )

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items

    api = Rest()
    api.include(Module(Catalog))
    with TestClient(api.asgi(Boot(api))):
        assert calls == []


async def test_query_schema_preserves_custom_constructor_with_overrides() -> (
    None
):
    class CustomFilterSchema(BaseSchema):
        price_limit: int

        def __init__(self, **data: object) -> None:
            assert vars(self) == {}
            super().__init__(**data)

    async def provide_filters(
        filters: Annotated[CustomFilterSchema, Query()],
    ) -> CustomFilterSchema:
        return filters

    async def unrelated() -> None:
        return None

    @rest.query
    async def find_items(
        filters: Annotated[CustomFilterSchema, Depends(provide_filters)],
    ) -> ResultSchema:
        return ResultSchema(
            price=filters.price_limit,
            tags=[],
            original_type=type(filters) is CustomFilterSchema,
            raw_query="",
        )

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items

    api = Rest()
    api.include(Module(Catalog))
    app = api.asgi(Boot(api))
    async with TestRest(app) as client:
        direct = await client.get("/api/catalog/v0/find?price-limit=3")
        app.dependency_overrides[unrelated] = unrelated
        rebuilt = await client.get("/api/catalog/v0/find?price-limit=4")

    assert direct.status_code == 200, direct.text
    assert direct.json()["originalType"] is True
    assert rebuilt.status_code == 200, rebuilt.text
    assert rebuilt.json()["price"] == 4
    assert rebuilt.json()["originalType"] is True
