from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import APIRouter, FastAPI, Query, WebSocket

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.common import BoundAction, bindings
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.mount import mount_actions
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("bad/name", "Invalid REST module name"),
        ("ProductItems", "Duplicate REST module mount /api/product-items/v1"),
    ],
)
def test_module_mount_rejects_an_invalid_or_shared_name(
    name: str, message: str
) -> None:
    @rest.query
    async def list_items() -> None:
        pass

    def installed_version() -> int:
        return 1

    def other_version() -> int:
        return 1

    selected = BoundAction(
        list_items,
        "list_items",
        (),
        tuple(bindings(list_items)),
        read_module_major=installed_version,
        module_name="product-items",
    )
    other = selected._replace(read_module_major=other_version, module_name=name)

    with pytest.raises(FastSproutError, match=message):
        mount_actions(FastAPI(), (selected, other), "/api", [])


async def test_annotated_query_uses_kebab_case_and_retains_validation() -> None:
    class PriceSchema(BaseSchema):
        amount: int

    @rest.get("/price")
    async def price(
        price_limit: Annotated[int, Query(gt=0, description="Max price")],
    ) -> PriceSchema:
        return PriceSchema(amount=price_limit)

    class Catalog(Facade):
        quote = staticmethod(price)

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        url = "/api/catalog/v0/price"
        accepted = await client.get(url, params={"price-limit": 12})
        rejected = await client.get(url, params={"price-limit": 0})
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    assert accepted.json() == {"amount": 12}
    assert rejected.status_code == 422
    parameter = schema["paths"]["/price"]["get"]["parameters"][0]
    assert parameter["name"] == "price-limit"
    assert parameter["description"] == "Max price"


@pytest.mark.asyncio
@pytest.mark.parametrize("docs", [False, True])
@pytest.mark.parametrize(
    ("register", "message"),
    [
        (
            lambda *args, **kwargs: None,
            "REST registration did not create an API route",
        ),
        (
            lambda *args, required, **kwargs: None,
            "missing a required argument: 'required'",
        ),
    ],
)
async def test_missing_api_route_reports_framework_error(
    docs: bool,
    register: Callable[..., None],
    message: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    @rest.query
    async def health() -> bool:
        return True

    class Public(Facade):
        check: Callable[[], Awaitable[bool]] = health

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.openapi_url = "/openapi.json" if docs else None
    monkeypatch.setattr(APIRouter, "add_api_route", register)

    # when
    with pytest.raises(FastSproutError) as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert str(error.value).endswith(message)


@pytest.mark.asyncio
@pytest.mark.parametrize("docs", [False, True])
async def test_missing_websocket_route_reports_framework_error(
    docs: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    async def handle_chat(websocket: WebSocket) -> None:
        await websocket.accept()

    class Public(Facade):
        chat = rest.websocket("/chat")(handle_chat)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.openapi_url = "/openapi.json" if docs else None
    monkeypatch.setattr(
        FastAPI, "add_api_websocket_route", lambda *a, **k: None
    )

    # when
    with pytest.raises(FastSproutError) as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert str(error.value) == "REST registration did not create an API route"


@pytest.mark.asyncio
async def test_missing_api_route_after_existing_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    @rest.query
    async def first() -> bool:
        return True

    @rest.query
    async def second() -> bool:
        return True

    class Public(Facade):
        one: Callable[[], Awaitable[bool]] = first
        two: Callable[[], Awaitable[bool]] = second

    original = APIRouter.add_api_route

    def omit_second(
        router: APIRouter, path: str, *args: object, **kwargs: object
    ) -> None:
        if path != "/two":
            original(router, path, *args, **kwargs)

    monkeypatch.setattr(APIRouter, "add_api_route", omit_second)
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.openapi_url = None

    # when
    with pytest.raises(FastSproutError) as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert str(error.value) == "REST registration did not create an API route"


@pytest.mark.asyncio
async def test_missing_websocket_route_after_existing_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    async def first(websocket: WebSocket) -> None:
        await websocket.accept()

    async def second(websocket: WebSocket) -> None:
        await websocket.accept()

    class Public(Facade):
        one = rest.websocket("/one")(first)
        two = rest.websocket("/two")(second)

    original = FastAPI.add_api_websocket_route

    def omit_second(
        application: FastAPI, path: str, *args: object, **kwargs: object
    ) -> None:
        if path != "/two":
            original(application, path, *args, **kwargs)

    monkeypatch.setattr(FastAPI, "add_api_websocket_route", omit_second)
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.openapi_url = None

    # when
    with pytest.raises(FastSproutError) as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert str(error.value) == "REST registration did not create an API route"
