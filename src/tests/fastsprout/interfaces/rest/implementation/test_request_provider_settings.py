from collections.abc import AsyncIterator
from inspect import Parameter
from typing import Annotated

import pytest
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    BackgroundTasks,
    Request,
    Rest,
    Security,
    rest,
)
from fastsprout.interfaces.rest.implementation.execution import (
    adapt_request_provider,
    prepare_route_parameter,
)
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    label: str = "default"


class ResultSchema(BaseSchema):
    label: str


async def request_settings(
    request: Request, settings: CatalogSettings = Depends()
) -> ResultSchema:
    return ResultSchema(label=settings.label + request.url.path)


@rest.get("/value")
async def value(
    result: Annotated[ResultSchema, Depends(request_settings)],
) -> ResultSchema:
    return result


def product_context(
    product_id: int, settings: CatalogSettings = Depends()
) -> ResultSchema:
    return ResultSchema(label=f"{settings.label}/{product_id}")


@rest.get("/products/{product_id}")
async def product(
    result: ResultSchema = Depends(product_context),
) -> ResultSchema:
    return result


events: list[str] = []
basic = HTTPBasic()


def authenticate(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
) -> str:
    return credentials.username


def request_identity(
    request: Request,
    user: str = Depends(authenticate),
    settings: CatalogSettings = Depends(),
) -> ResultSchema:
    return ResultSchema(label=f"{settings.label}/{user}")


@rest.get("/identity")
async def identity(
    result: ResultSchema = Depends(request_identity),
) -> ResultSchema:
    return result


async def resource() -> AsyncIterator[ResultSchema]:
    events.append("open")
    try:
        yield ResultSchema(label="item")
    finally:
        events.append("close")


async def request_resource(
    request: Request,
    item: ResultSchema = Depends(resource),
    settings: CatalogSettings = Depends(),
) -> ResultSchema:
    return ResultSchema(label=f"{settings.label}/{item.label}")


def rate() -> int:
    return 1


def request_rates(
    request: Request, first: int = Depends(rate), second: int = Depends(rate)
) -> ResultSchema:
    return ResultSchema(label=f"{first}/{second}")


@rest.get("/rates")
async def rates(result: ResultSchema = Depends(request_rates)) -> ResultSchema:
    return result


@rest.get("/stream")
async def stream(
    background: BackgroundTasks,
    item: Annotated[ResultSchema, Depends(request_resource)],
) -> AsyncIterator[ResultSchema]:
    background.add_task(events.append, "background")
    events.append("item")
    yield item


class CatalogFacade(Facade):
    pass


class CallableReplacement:
    def __call__(self) -> ResultSchema:
        return ResultSchema(label="callable override")


class TestRequestProviderSettings:
    @pytest.mark.asyncio
    async def test_path_provider_uses_module_settings(self) -> None:
        # given
        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label="module")))

        # when
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get("/api/catalog/v0/products/7")

        # then
        assert response.json() == {"label": "module/7"}

    @pytest.mark.asyncio
    @pytest.mark.parametrize("override", [False, True])
    async def test_module_settings_and_fastapi_override(
        self, override: bool
    ) -> None:
        # given
        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label="module")))
        app = api.asgi(Boot(api))

        async def replacement(
            request: Request, settings: CatalogSettings = Depends()
        ) -> ResultSchema:
            return ResultSchema(label="override-" + settings.label)

        if override:
            app.dependency_overrides[request_settings] = replacement

        # when
        async with TestRest(app) as client:
            response = await client.get("/api/catalog/v0/value")

        # then
        assert response.json() == {
            "label": "override-module"
            if override
            else "module/api/catalog/v0/value"
        }

    @pytest.mark.asyncio
    async def test_nested_override_is_applied_and_cached(self) -> None:
        # given
        calls: list[int] = []

        def replacement() -> int:
            calls.append(5)
            return 5

        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label="module")))
        app = api.asgi(Boot(api))

        # when
        async with TestRest(app) as client:
            initial = await client.get("/api/catalog/v0/rates")
            app.dependency_overrides[rate] = replacement
            response = await client.get("/api/catalog/v0/rates")
            del app.dependency_overrides[rate]
            restored = await client.get("/api/catalog/v0/rates")

        # then
        assert initial.json() == {"label": "1/1"}
        assert response.json() == {"label": "5/5"}
        assert restored.json() == {"label": "1/1"}
        assert calls == [5]

    @pytest.mark.asyncio
    async def test_callable_override_without_function_annotations(self) -> None:
        # given
        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings()))
        app = api.asgi(Boot(api))
        app.dependency_overrides[request_settings] = CallableReplacement()

        # when
        async with TestRest(app) as client:
            response = await client.get("/api/catalog/v0/value")

        # then
        assert response.json() == {"label": "callable override"}

    @pytest.mark.asyncio
    async def test_native_override_of_module_settings(self) -> None:
        # given
        def replacement() -> CatalogSettings:
            return CatalogSettings(label="overridden")

        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label="module")))
        app = api.asgi(Boot(api))
        app.dependency_overrides[CatalogSettings] = replacement

        # when
        async with TestRest(app) as client:
            response = await client.get("/api/catalog/v0/value")

        # then
        assert response.json() == {"label": "overridden/api/catalog/v0/value"}

    def test_settings_without_module_owner_are_left_to_fastapi(self) -> None:
        # given
        provider = request_settings

        # when
        result = adapt_request_provider(provider, None)

        # then
        assert result is provider

    @pytest.mark.asyncio
    async def test_nested_native_security_remains_active(self) -> None:
        # given
        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label="module")))

        # when
        async with TestRest(api.asgi(Boot(api))) as client:
            rejected = await client.get("/api/catalog/v0/identity")
            accepted = await client.get(
                "/api/catalog/v0/identity", auth=("Ada", "secret")
            )
            schema = (await client.get("/api/catalog/v0/openapi.json")).json()

        # then
        assert rejected.status_code == 401
        assert accepted.json() == {"label": "module/Ada"}
        assert schema["paths"]["/identity"]["get"]["security"] == [
            {"HTTPBasic": []}
        ]

    def test_non_callable_implicit_provider_is_left_for_validation(
        self,
    ) -> None:
        # given
        parameter = Parameter(
            "result",
            Parameter.POSITIONAL_OR_KEYWORD,
            annotation=42,
            default=Depends(),
        )

        # when
        result = prepare_route_parameter(parameter, path_names=(), owner=None)

        # then
        assert result is parameter

    @pytest.mark.asyncio
    async def test_resource_lives_until_stream_finishes(self) -> None:
        # given
        events.clear()
        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label="module")))

        # when
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get("/api/catalog/v0/stream")

        # then
        assert response.content == b'{"label":"module/item"}\n'
        assert events == ["open", "item", "background", "close"]
