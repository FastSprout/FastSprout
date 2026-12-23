"""Query names follow Pydantic's effective alias priority."""

from typing import Annotated

import pytest
from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient
from pydantic import Field, model_validator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class FiltersSchema(BaseSchema):
    price_limit: int = Field(alias="unused-price", alias_priority=1)
    category_name: str = Field(
        validation_alias="unused-category", alias_priority=1
    )
    stock_level: int = Field(alias="stock", alias_priority=2)


async def test_query_schema_uses_effective_generated_aliases() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[FiltersSchema, Query()],
    ) -> FiltersSchema:
        return filters

    class Catalog(Facade):
        find = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/find?price-limit=3&category-name=books&stock=2"
        )
        spec = (await client.get("/api/catalog/v0/openapi.json")).json()

    assert response.status_code == 200, response.text
    assert response.json() == {
        "priceLimit": 3,
        "categoryName": "books",
        "stock": 2,
    }
    parameters = spec["paths"]["/find"]["get"]["parameters"]
    assert [parameter["name"] for parameter in parameters] == [
        "price-limit",
        "category-name",
        "stock",
    ]


async def test_query_schema_validator_receives_native_aliases() -> None:
    seen: list[object] = []

    class ValidatedSchema(BaseSchema):
        price_limit: int

        @model_validator(mode="before")
        @classmethod
        def remember(cls, value: object) -> object:
            seen.append(value)
            return value

    @rest.query
    async def find_items(
        filters: Annotated[ValidatedSchema, Query()],
    ) -> ValidatedSchema:
        return filters

    class Catalog(Facade):
        find = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        kebab = await client.get("/api/catalog/v0/find?price-limit=3")
        camel = await client.get("/api/catalog/v0/find?priceLimit=4")
        spec = (await client.get("/api/catalog/v0/openapi.json")).json()

    assert kebab.status_code == camel.status_code == 200
    assert seen == [{"priceLimit": "3"}, {"priceLimit": "4"}]
    assert spec["paths"]["/find"]["get"]["parameters"][0]["name"] == (
        "price-limit"
    )


@pytest.mark.parametrize("kind", ["alias", "validation"])
async def test_empty_query_alias_matches_fastapi(kind: str) -> None:
    # given
    async def alias(value_name: Annotated[str, Query(alias="")]) -> str:
        return value_name

    async def validation(
        value_name: Annotated[str, Query(validation_alias="")],
    ) -> str:
        return value_name

    handler = alias if kind == "alias" else validation
    native = FastAPI()
    native.add_api_route("/value", handler, methods=["GET"])

    class Catalog(Facade):
        value = rest.get("/value")(handler)

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with (
        TestRest(native) as expected,
        TestRest(api.asgi(Boot(api))) as client,
    ):
        native_response = await expected.get("/value?value_name=book")
        response = await client.get("/api/catalog/v0/value?value_name=book")
        native_missing = await expected.get("/value?value-name=book")
        missing = await client.get("/api/catalog/v0/value?value-name=book")
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert response.status_code == native_response.status_code == 200
    assert response.json() == native_response.json()
    assert missing.status_code == native_missing.status_code == 422
    assert missing.json() == native_missing.json()
    assert (
        schema["paths"]["/value"]["get"]["parameters"]
        == (native.openapi()["paths"]["/value"]["get"]["parameters"])
    )


@pytest.mark.parametrize("kind", ["alias", "validation"])
def test_empty_websocket_query_alias_matches_fastapi(kind: str) -> None:
    # given
    async def alias(
        websocket: WebSocket, room_name: Annotated[str, Query(alias="")]
    ) -> None:
        await websocket.accept()
        await websocket.send_text(room_name)
        await websocket.close()

    async def validation(
        websocket: WebSocket,
        room_name: Annotated[str, Query(validation_alias="")],
    ) -> None:
        await alias(websocket, room_name)

    handler = alias if kind == "alias" else validation
    native = FastAPI()
    native.add_api_websocket_route("/chat", handler)

    class Catalog(Facade):
        chat = rest.websocket("/chat")(handler)

    api = Rest()
    api.include(Module(Catalog))

    # when
    with (
        TestClient(native) as expected,
        TestClient(api.asgi(Boot(api))) as client,
    ):
        with (
            expected.websocket_connect("/chat?room_name=books") as native_ws,
            client.websocket_connect(
                "/api/catalog/v0/chat?room_name=books"
            ) as ws,
        ):
            native_message = native_ws.receive_text()
            message = ws.receive_text()
        with pytest.raises(WebSocketDisconnect) as native_error:
            with expected.websocket_connect("/chat?room-name=books"):
                pass
        with pytest.raises(WebSocketDisconnect) as error:
            with client.websocket_connect(
                "/api/catalog/v0/chat?room-name=books"
            ):
                pass

    # then
    assert message == native_message == "books"
    assert error.value.code == native_error.value.code
    assert error.value.reason == native_error.value.reason
