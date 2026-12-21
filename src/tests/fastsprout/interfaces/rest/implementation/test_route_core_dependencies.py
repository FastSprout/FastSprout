from asyncio import gather
from collections.abc import AsyncIterator
from typing import Annotated

import pytest

from fastsprout.boot import Boot
from fastsprout.core import DependencyInjector, Depends
from fastsprout.interfaces.rest import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
    HTTPException,
    Request,
    Rest,
    Security,
    WebSocket,
    rest,
)
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestClient, TestRest


class RouteSettings(BaseSettings):
    label: str = "default"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("fail", "status", "body"),
    [(False, 200, 12), (True, 418, {"detail": "failure"})],
)
@pytest.mark.parametrize(
    ("cache", "expected"),
    [
        (True, ["open:module", "audit:module:GET", "action", "close:module"]),
        (
            False,
            [
                "open:module",
                "open:module",
                "audit:module:GET",
                "action",
                "close:module",
                "close:module",
            ],
        ),
    ],
)
async def test_http_route_dependencies_use_module_settings(
    fail: bool,
    status: int,
    body: int | dict[str, str],
    cache: bool,
    expected: list[str],
) -> None:
    # given
    events: list[str] = []

    async def authorize(
        settings: RouteSettings = Depends(),
    ) -> AsyncIterator[None]:
        events.append(f"open:{settings.label}")
        try:
            yield
        finally:
            events.append(f"close:{settings.label}")

    async def audit(
        request: Request, settings: RouteSettings = Depends()
    ) -> None:
        events.append(f"audit:{settings.label}:{request.method}")

    @rest(dependencies=[Depends(authorize)])
    class PricesService:
        @rest.get(
            "/price",
            dependencies=[Depends(authorize, use_cache=cache), Depends(audit)],
        )
        async def price(self, fail: bool = False) -> int:
            events.append("action")
            if fail:
                raise HTTPException(status_code=418, detail="failure")
            return 12

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog, RouteSettings(label="module")))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/price", params={"fail": str(fail).lower()}
        )

    # then
    assert response.status_code == status
    assert response.json() == body
    assert events == expected


def test_websocket_route_dependency_uses_module_settings() -> None:
    # given
    events: list[str] = []

    async def authorize(settings: RouteSettings = Depends()) -> None:
        events.append(settings.label)

    @rest(dependencies=[Depends(authorize)])
    class ChatService:
        @rest.websocket("/chat", dependencies=[])
        async def chat(self, websocket: WebSocket) -> None:
            await websocket.accept()
            await websocket.close()

    class Catalog(Facade):
        chat: ChatService

    api = Rest()
    api.include(Module(Catalog, RouteSettings(label="module")))

    # when
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect("/api/catalog/v0/chat"):
            pass

    # then
    assert events == ["module"]


@pytest.mark.asyncio
async def test_route_dependency_overrides_follow_the_active_module() -> None:
    # given
    events: list[str] = []
    injectors: list[DependencyInjector] = []

    async def authorize(settings: RouteSettings = Depends()) -> None:
        events.append(f"original:{settings.label}")

    async def native_override(settings: RouteSettings = Depends()) -> None:
        events.append(f"native:{settings.label}")

    async def core_override(
        request: Request, settings: RouteSettings = Depends()
    ) -> None:
        events.append(f"core:{settings.label}:{request.method}")

    @rest.get("/price", dependencies=[Depends(authorize)])
    async def price() -> int:
        return 12

    class Catalog(Facade):
        value = price

    api = Rest()
    api.include(
        Module(
            Catalog, RouteSettings(label="module"), configure=injectors.append
        )
    )
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        path = "/api/catalog/v0/price"
        responses = [await client.get(path)]
        app.dependency_overrides[authorize] = native_override
        responses.append(await client.get(path))
        injectors[0].dependency_overrides[authorize] = core_override
        responses.append(await client.get(path))
        del app.dependency_overrides[authorize]
        responses.append(await client.get(path))

    # then
    assert [response.status_code for response in responses] == [200] * 4
    assert events == [
        "original:module",
        "native:module",
        "native:module",
        "core:module:GET",
    ]


@pytest.mark.asyncio
async def test_route_dependencies_keep_module_settings_isolated() -> None:
    # given
    observed: list[tuple[str, str]] = []

    async def authorize(
        request: Request, settings: RouteSettings = Depends()
    ) -> None:
        observed.append((request.url.path, settings.label))

    @rest.get("/price", dependencies=[Depends(authorize)])
    async def first() -> int:
        return 1

    @rest.get("/price", dependencies=[Depends(authorize)])
    async def second() -> int:
        return 2

    class First(Facade):
        price = first

    class Second(Facade):
        price = second

    api = Rest()
    api.include(Module(First, RouteSettings(label="first")))
    api.include(Module(Second, RouteSettings(label="second")))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        responses = await gather(
            client.get("/api/first/v0/price"),
            client.get("/api/second/v0/price"),
        )

    # then
    assert [response.json() for response in responses] == [1, 2]
    assert sorted(observed) == [
        ("/api/first/v0/price", "first"),
        ("/api/second/v0/price", "second"),
    ]


@pytest.mark.asyncio
async def test_route_dependency_keeps_native_security_and_openapi() -> None:
    # given
    observed: list[str] = []
    bearer = HTTPBearer()

    async def authorize(
        credentials: Annotated[HTTPAuthorizationCredentials, Security(bearer)],
        settings: RouteSettings = Depends(),
    ) -> None:
        if credentials.credentials != "token":
            raise HTTPException(status_code=403, detail="Invalid token")
        observed.append(f"{settings.label}:{credentials.credentials}")

    @rest.get("/price", dependencies=[Depends(authorize)])
    async def price() -> int:
        return 12

    class Catalog(Facade):
        value = price

    api = Rest()
    api.include(Module(Catalog, RouteSettings(label="module")))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        denied = await client.get("/api/catalog/v0/price")
        forbidden = await client.get(
            "/api/catalog/v0/price", headers={"Authorization": "Bearer invalid"}
        )
        allowed = await client.get(
            "/api/catalog/v0/price", headers={"Authorization": "Bearer token"}
        )
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert denied.status_code == 401
    assert forbidden.status_code == 403
    assert allowed.json() == 12
    assert observed == ["module:token"]
    assert schema["paths"]["/price"]["get"]["security"] == [{"HTTPBearer": []}]
    assert "403" in schema["paths"]["/price"]["get"]["responses"]
