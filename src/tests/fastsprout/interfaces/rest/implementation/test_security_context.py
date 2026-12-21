"""Resolve action context inside native security providers."""

import asyncio
from collections.abc import AsyncGenerator
from typing import Annotated

import pytest
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.testclient import TestClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Context, Depends
from fastsprout.interfaces.rest import (
    HTTPException,
    Rest,
    Security,
    WebSocket,
    rest,
)
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class AccountSettings(BaseSettings):
    label: str = "default"


class RequestContextSchema(BaseSchema):
    label: str


class AccountSchema(BaseSchema):
    label: str
    username: str
    shared: bool


events: list[str] = []
basic = HTTPBasic()


async def request_context(
    settings: AccountSettings = Depends(),
) -> AsyncGenerator[RequestContextSchema, None]:
    events.append("open")
    try:
        yield RequestContextSchema(label=settings.label)
    finally:
        events.append("close")


context_value: RequestContextSchema = Context(request_context)


async def guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    context: RequestContextSchema = context_value,
) -> AccountSchema:
    return AccountSchema(
        label=context.label, username=credentials.username, shared=False
    )


async def guarded_annotated(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    context: Annotated[RequestContextSchema, context_value],
) -> AccountSchema:
    return AccountSchema(
        label=context.label, username=credentials.username, shared=False
    )


async def overridden_guard(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    context: RequestContextSchema = context_value,
) -> AccountSchema:
    return AccountSchema(
        label=context.label,
        username=f"override/{credentials.username}",
        shared=False,
    )


async def rejected_guard(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    context: RequestContextSchema = context_value,
) -> AccountSchema:
    raise HTTPException(403, detail=f"{context.label}/{credentials.username}")


async def socket_guard(
    socket: WebSocket, context: RequestContextSchema = context_value
) -> AccountSchema:
    return AccountSchema(
        label=context.label, username=socket.headers["x-name"], shared=True
    )


@rest.get("/core")
async def core_account(
    account: Annotated[AccountSchema, Depends(guarded)],
    context: RequestContextSchema = context_value,
) -> AccountSchema:
    return AccountSchema(
        label=context.label,
        username=account.username,
        shared=account.label == context.label,
    )


@rest.get("/native")
async def native_account(
    account: Annotated[AccountSchema, Security(guarded)],
    context: RequestContextSchema = context_value,
) -> AccountSchema:
    return AccountSchema(
        label=context.label,
        username=account.username,
        shared=account.label == context.label,
    )


@rest.get("/annotated")
async def annotated_account(
    account: Annotated[AccountSchema, Security(guarded_annotated)],
    context: RequestContextSchema = context_value,
) -> AccountSchema:
    return AccountSchema(
        label=context.label,
        username=account.username,
        shared=account.label == context.label,
    )


@rest.get("/rejected")
async def rejected_account(
    account: Annotated[AccountSchema, Security(rejected_guard)],
) -> AccountSchema:
    return account


@rest.get("/stream")
async def streamed_account(
    account: Annotated[AccountSchema, Security(guarded)],
) -> AsyncGenerator[AccountSchema, None]:
    events.append("stream")
    yield account


@rest.websocket("/socket")
async def socket_account(
    socket: WebSocket, account: Annotated[AccountSchema, Security(socket_guard)]
) -> None:
    await socket.accept()
    await socket.send_text(f"{account.label}/{account.username}")
    await socket.close()


class AccountFacade(Facade): ...


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["core", "native", "annotated"])
async def test_context_is_shared_with_action_and_cleaned_up(
    endpoint: str,
) -> None:
    # given
    events.clear()
    api = Rest()
    api.include(Module(AccountFacade, AccountSettings(label="module")))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        path = f"/api/account/v0/{endpoint}"
        denied = await client.get(path)
        response = await client.get(path, auth=("Ada", "secret"))
        definition = (await client.get("/api/account/v0/openapi.json")).json()

    # then
    assert denied.status_code == 401
    assert response.json() == {
        "label": "module",
        "username": "Ada",
        "shared": True,
    }
    assert events == ["open", "close"]
    assert definition["paths"][f"/{endpoint}"]["get"]["security"] == [
        {"HTTPBasic": []}
    ]
    assert "parameters" not in definition["paths"][f"/{endpoint}"]["get"]


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["core", "native"])
async def test_context_with_native_security_override(endpoint: str) -> None:
    # given
    events.clear()
    api = Rest()
    api.include(Module(AccountFacade, AccountSettings(label="module")))
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        app.dependency_overrides[guarded] = overridden_guard
        response = await client.get(
            f"/api/account/v0/{endpoint}", auth=("Ada", "secret")
        )

    # then
    username = "override/Ada" if endpoint == "native" else "Ada"
    assert response.json() == {
        "label": "module",
        "username": username,
        "shared": True,
    }
    assert events == ["open", "close"]


@pytest.mark.asyncio
async def test_context_uses_each_hosts_settings() -> None:
    # given
    events.clear()
    first = Rest()
    first.include(Module(AccountFacade, AccountSettings(label="first")))
    second = Rest()
    second.include(Module(AccountFacade, AccountSettings(label="second")))

    # when
    async def request(api: Rest) -> str:
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get(
                "/api/account/v0/native", auth=("Ada", "secret")
            )
            return str(response.json()["label"])

    first_label, second_label = await asyncio.gather(
        request(first), request(second)
    )

    # then
    assert first_label == "first"
    assert second_label == "second"
    assert events.count("open") == events.count("close") == 2


@pytest.mark.asyncio
async def test_context_is_closed_when_security_rejects() -> None:
    # given
    events.clear()
    api = Rest()
    api.include(Module(AccountFacade, AccountSettings(label="module")))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/account/v0/rejected", auth=("Ada", "secret")
        )

    # then
    assert response.status_code == 403
    assert response.json()["detail"] == "module/Ada"
    assert events == ["open", "close"]


def test_context_inside_websocket_security() -> None:
    # given
    events.clear()
    api = Rest()
    api.include(Module(AccountFacade, AccountSettings(label="module")))

    # when
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect(
            "/api/account/v0/socket", headers={"X-Name": "Ada"}
        ) as socket:
            result = socket.receive_text()

    # then
    assert result == "module/Ada"
    assert events == ["open", "close"]


@pytest.mark.asyncio
async def test_context_stays_open_while_streaming() -> None:
    # given
    events.clear()
    api = Rest()
    api.include(Module(AccountFacade, AccountSettings(label="module")))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/account/v0/stream", auth=("Ada", "secret")
        )

    # then
    assert response.status_code == 200
    assert "module" in response.text
    assert events == ["open", "stream", "close"]
