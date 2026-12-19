from typing import Annotated

import pytest
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, dataclass
from fastsprout.interfaces.rest import Rest, Security, rest
from fastsprout.interfaces.rest.implementation.execution import (
    adapt_request_provider,
)
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    label: str = "default"


class ProfileSchema(BaseSchema):
    username: str


basic = HTTPBasic()
policy_calls: list[str] = []


def configured_label(settings: CatalogSettings = Depends()) -> str:
    return settings.label


def policy(prefix: str = Depends(configured_label)) -> str:
    policy_calls.append(prefix)
    return prefix


class BoundPolicy:
    def label(self, prefix: str = Depends(configured_label)) -> str:
        policy_calls.append(prefix)
        return prefix


bound_policy = BoundPolicy()


async def bound_guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    prefix: str = Depends(bound_policy.label),
    again: str = Depends(bound_policy.label),
) -> ProfileSchema:
    return ProfileSchema(username=f"{prefix}/{again}/{credentials.username}")


@rest.get("/bound")
async def bound_profile(
    value: Annotated[ProfileSchema, Security(bound_guarded)],
) -> ProfileSchema:
    return value


async def guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    prefix: str = Depends(policy),
    again: str = Depends(policy),
    uncached: str = Depends(policy, use_cache=False),
) -> ProfileSchema:
    return ProfileSchema(
        username=f"{prefix}/{again}/{uncached}/{credentials.username}"
    )


@rest.get("/profile")
async def profile(
    value: Annotated[ProfileSchema, Security(guarded)],
) -> ProfileSchema:
    return value


class CatalogFacade(Facade): ...


@pytest.mark.asyncio
async def test_nested_settings_keep_native_security_and_overrides() -> None:
    # given
    api = Rest()
    api.include(Module(CatalogFacade, CatalogSettings(label="module")))
    app = api.asgi(Boot(api))
    policy_calls.clear()

    def replacement(settings: CatalogSettings = Depends()) -> str:
        return f"override/{settings.label}"

    # when
    async with TestRest(app) as client:
        path = "/api/catalog/v0/profile"
        denied = await client.get(path)
        first = await client.get(path, auth=("Ada", "secret"))
        app.dependency_overrides[policy] = replacement
        second = await client.get(path, auth=("Ada", "secret"))
        del app.dependency_overrides[policy]
        app.dependency_overrides[configured_label] = replacement
        third = await client.get(path, auth=("Ada", "secret"))
        del app.dependency_overrides[configured_label]
        restored = await client.get(path, auth=("Ada", "secret"))
        calls = policy_calls.copy()
        policy_calls.clear()
        bound = await client.get(
            "/api/catalog/v0/bound", auth=("Ada", "secret")
        )
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert denied.status_code == 401
    assert [
        response.json() for response in (first, second, third, restored)
    ] == [
        {"username": "module/module/module/Ada"},
        {"username": "override/module/override/module/override/module/Ada"},
        {"username": "override/module/override/module/override/module/Ada"},
        {"username": "module/module/module/Ada"},
    ]
    assert calls == [
        "module",
        "module",
        "override/module",
        "override/module",
        "module",
        "module",
    ]
    assert bound.json() == {"username": "module/module/Ada"}
    assert policy_calls == ["module"]
    assert schema["paths"]["/profile"]["get"]["security"] == [{"HTTPBasic": []}]


def test_recursive_dependency_is_not_expanded_forever() -> None:
    # given
    def recursive(value: str = Depends()) -> str:
        return value

    recursive.__defaults__ = (Depends(recursive),)

    # when
    result = adapt_request_provider(recursive, None)

    # then
    assert result is recursive


def test_unhashable_provider_is_left_to_fastapi() -> None:
    # given
    @dataclass
    class Provider:
        value: int = 1

        def __call__(self) -> int:
            return self.value

    provider = Provider()

    def outer(value: int = Depends(provider)) -> int:
        return value

    # when
    result = adapt_request_provider(outer, None)

    # then
    assert result is outer
