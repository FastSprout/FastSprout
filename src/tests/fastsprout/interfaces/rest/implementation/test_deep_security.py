"""Resolve module dependencies through nested security providers."""

from collections.abc import Callable
from typing import Annotated

from fastapi.security import HTTPBasic, HTTPBasicCredentials

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, DependencyInjector, Depends
from fastsprout.interfaces.rest import Rest, Security, rest
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class AccountSettings(BaseSettings):
    label: str = "default"


class AccountSchema(BaseSchema):
    name: str


def configured_label(settings: AccountSettings = Depends()) -> str:
    return settings.label


def nest(provider: Callable[[], str], depth: int) -> Callable[[], str]:
    for _ in range(depth):

        def nested(value: str = Depends(provider)) -> str:
            return value

        provider = nested
    return provider


deep_label = nest(configured_label, 12)
basic = HTTPBasic()


async def guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    label: str = Depends(deep_label),
) -> AccountSchema:
    return AccountSchema(name=f"{label}/{credentials.username}")


@rest.get("/account")
async def account(
    value: Annotated[AccountSchema, Security(guarded)],
) -> AccountSchema:
    return value


class AccountFacade(Facade): ...


async def test_deep_security_preserves_settings_and_overrides() -> None:
    # given
    injectors: list[DependencyInjector] = []

    def configure(injector: DependencyInjector) -> None:
        injectors.append(injector)

    def replacement(settings: AccountSettings = Depends()) -> str:
        return f"override/{settings.label}"

    api = Rest()
    api.include(
        Module(
            AccountFacade, AccountSettings(label="module"), configure=configure
        )
    )
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        path = "/api/account/v0/account"
        denied = await client.get(path)
        original = await client.get(path, auth=("Ada", "secret"))
        injectors[-1].dependency_overrides[configured_label] = replacement
        core = await client.get(path, auth=("Ada", "secret"))
        app.dependency_overrides[configured_label] = lambda: "native"
        native = await client.get(path, auth=("Ada", "secret"))
        schema = (await client.get("/api/account/v0/openapi.json")).json()

    # then
    assert denied.status_code == 401
    assert original.json() == {"name": "module/Ada"}
    assert core.json() == {"name": "override/module/Ada"}
    assert native.json() == {"name": "native/Ada"}
    assert schema["paths"]["/account"]["get"]["security"] == [{"HTTPBasic": []}]
