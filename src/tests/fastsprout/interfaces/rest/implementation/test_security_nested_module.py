from functools import partial
from typing import Annotated

import pytest
from fastapi import Depends as NativeDepends
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, dataclass
from fastsprout.interfaces.rest import Request, Rest, Security, rest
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


class CallablePolicy:
    async def __call__(self, settings: CatalogSettings = Depends()) -> str:
        return settings.label


callable_policy = CallablePolicy()
partial_policy = partial(callable_policy)


class RequestPolicy:
    def __call__(
        self, request: Request, settings: CatalogSettings = Depends()
    ) -> ProfileSchema:
        return ProfileSchema(username=f"{settings.label}/{request.method}")


request_policy = RequestPolicy()


@rest.get("/request-policy")
async def request_profile(
    value: ProfileSchema = Depends(request_policy),
) -> ProfileSchema:
    return value


async def callable_guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    prefix: str = Depends(callable_policy),
    partial_prefix: str = Depends(partial_policy),
) -> ProfileSchema:
    return ProfileSchema(
        username=f"{prefix}/{partial_prefix}/{credentials.username}"
    )


@rest.get("/callable")
async def callable_profile(
    value: Annotated[ProfileSchema, Security(callable_guarded)],
) -> ProfileSchema:
    return value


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


async def native_guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    prefix: str = NativeDepends(policy),
    again: str = NativeDepends(policy),
) -> ProfileSchema:
    return ProfileSchema(username=f"{prefix}/{again}/{credentials.username}")


@rest.get("/native-helper")
async def native_helper_profile(
    value: Annotated[ProfileSchema, Security(native_guarded)],
) -> ProfileSchema:
    return value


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
        bound_calls = policy_calls.copy()
        policy_calls.clear()
        native_path = "/api/catalog/v0/native-helper"
        native_denied = await client.get(native_path)
        native_original = await client.get(native_path, auth=("Ada", "secret"))
        app.dependency_overrides[policy] = replacement
        native_outer = await client.get(native_path, auth=("Ada", "secret"))
        del app.dependency_overrides[policy]
        app.dependency_overrides[configured_label] = replacement
        native_inner = await client.get(native_path, auth=("Ada", "secret"))
        native_calls = policy_calls.copy()
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert native_denied.status_code == 401
    assert [
        response.json()
        for response in (native_original, native_outer, native_inner)
    ] == [
        {"username": "module/module/Ada"},
        {"username": "override/module/override/module/Ada"},
        {"username": "override/module/override/module/Ada"},
    ]
    assert native_calls == ["module", "override/module"]
    assert schema["paths"]["/native-helper"]["get"]["security"] == [
        {"HTTPBasic": []}
    ]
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
    assert bound_calls == ["module"]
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


def test_unresolved_provider_annotation_is_left_to_fastapi() -> None:
    # given
    def provider() -> str:
        return "value"

    provider.__annotations__["return"] = "MissingType"

    # when
    result = adapt_request_provider(provider, None)

    # then
    assert result is provider


@pytest.mark.asyncio
async def test_callable_dependency_uses_module_settings() -> None:
    # given
    api = Rest()
    api.include(Module(CatalogFacade, CatalogSettings(label="module")))
    app = api.asgi(Boot(api))

    def replacement(settings: CatalogSettings = Depends()) -> str:
        return f"override/{settings.label}"

    # when
    async with TestRest(app) as client:
        path = "/api/catalog/v0/callable"
        first = await client.get(path, auth=("Ada", "secret"))
        request = await client.get("/api/catalog/v0/request-policy")
        app.dependency_overrides[callable_policy] = replacement
        second = await client.get(path, auth=("Ada", "secret"))
        app.dependency_overrides[partial_policy] = replacement
        third = await client.get(path, auth=("Ada", "secret"))
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert first.json() == {"username": "module/module/Ada"}
    assert request.json() == {"username": "module/GET"}
    assert second.json() == {"username": "override/module/module/Ada"}
    assert third.json() == {"username": "override/module/override/module/Ada"}
    assert schema["paths"]["/callable"]["get"]["security"] == [
        {"HTTPBasic": []}
    ]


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
