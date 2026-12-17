from collections.abc import Awaitable, Callable, Coroutine
from typing import get_type_hints

import pytest
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from fastsprout.boot import Boot
from fastsprout.core import Depends as ActionDepends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .fixtures import Item


@pytest.mark.asyncio
@pytest.mark.parametrize("inherited", [False, True])
@pytest.mark.parametrize("wildcard", [False, True])
@pytest.mark.parametrize("alternate_case", [False, True])
async def test_generated_error_responses_match_configured_range(
    inherited: bool,
    wildcard: bool,
    alternate_case: bool,
) -> None:
    class Problem(BaseModel):
        detail: str

    descriptions = {"4XX": "Client problem", "5XX": "Server problem"}
    if not wildcard:
        descriptions = {"default": "Problem"}
    model = {} if alternate_case else {"model": Problem}
    responses = {
        key.swapcase() if alternate_case else key: {
            "description": text,
            **model,
        }
        for key, text in descriptions.items()
    }

    async def authorize() -> None:
        raise HTTPException(403)

    @rest.query(
        dependencies=[Depends(authorize)],
        responses={} if inherited else responses,
    )
    async def read_item() -> None:
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[[], Awaitable[None]] = read_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    if inherited:
        app.router.responses.update(responses)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        operation = (await client.get("/api/public/v0/openapi.json")).json()[
            "paths"
        ]["/item"]["get"]

    client_source, server_source = (
        ("4XX", "5XX") if wildcard else ("default", "default")
    )
    saved = operation["responses"]
    assert saved["404"] == saved["403"] == saved[client_source]
    assert saved["500"] == saved[server_source]


@pytest.mark.asyncio
async def test_custom_route_class_wraps_the_rest_action() -> None:
    class HeaderRoute(APIRoute):
        def get_route_handler(
            self,
        ) -> Callable[[Request], Coroutine[object, object, Response]]:
            assert get_type_hints(self.endpoint) == {
                "limit": int,
                "return": int,
            }
            handler = super().get_route_handler()

            async def wrapped(request: Request) -> Response:
                response = await handler(request)
                response.headers["x-route"] = "custom"
                response.headers["x-endpoint-module"] = self.endpoint.__module__
                response.headers["x-endpoint-name"] = self.endpoint.__qualname__
                return response

            return wrapped

    @rest.get("/custom", route_class_override=HeaderRoute)
    async def read_limit(
        limit: int = 7, offset: int = ActionDepends(lambda: 0)
    ) -> int:
        return limit + offset

    class Public(Facade):
        read: Callable[[], Awaitable[int]] = read_limit

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/custom")
    assert response.json() == 7
    assert response.headers["x-route"] == "custom"
    assert response.headers["x-endpoint-module"] == __name__
    assert response.headers["x-endpoint-name"].endswith("read_limit")


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.asyncio
async def test_route_content_type_matches_native_fastapi(strict: bool) -> None:
    async def create(item: Item) -> Item:
        return item

    class Public(Facade):
        submit = rest.post("/submit", strict_content_type=strict)(create)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.add_api_route(
        "/native", create, methods=["POST"], strict_content_type=strict
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        native = await client.post("/native", content=b'{"value": 4}')
        wrapped = await client.post(
            "/api/public/v0/submit", content=b'{"value": 4}'
        )
    assert wrapped.status_code == native.status_code
    assert wrapped.json() == native.json()


@pytest.mark.asyncio
async def test_custom_callbacks_and_operation_id_are_documented() -> None:
    callback = APIRouter()

    @callback.post("{$callback_url}/notifications")
    async def notify(item: Item) -> None:
        pass

    def operation_id(route: APIRoute) -> str:
        return f"custom_{route.name}"

    @rest.post(
        "/create",
        callbacks=callback.routes,
        generate_unique_id_function=operation_id,
    )
    async def create_item(item: Item) -> Item:
        return item

    class Public(Facade):
        create: Callable[[Item], Awaitable[Item]] = create_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    operation = schema["paths"]["/create"]["post"]
    assert operation["operationId"] == "custom_create"
    assert "{$callback_url}/notifications" in operation["callbacks"]["notify"]
