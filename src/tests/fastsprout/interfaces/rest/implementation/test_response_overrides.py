from collections.abc import Awaitable, Callable

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel
from starlette.background import BackgroundTask

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.status import HttpStatus
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("code", "status_name"),
    [
        (200, None),
        (201, "HTTP_201_CREATED"),
        (500, "HTTP_500_INTERNAL_SERVER_ERROR"),
    ],
)
async def test_detected_success_exception_keeps_native_response_model(
    code: int,
    status_name: HttpStatus | None,
) -> None:
    class Item(BaseModel):
        value: int

    class Problem(BaseModel):
        detail: str

    async def dependency() -> None:
        if code < 0:
            raise HTTPException(code)

    @rest.query(
        status_code=status_name,
        dependencies=[Depends(dependency)],
        responses={"default": {"model": Problem}},
    )
    async def exposed_item(fail: bool = False) -> Item:
        if fail:
            raise HTTPException(code)
        return Item(value=1)

    class Public(Facade):
        item: Callable[..., Awaitable[Item]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        operation = (await client.get("/api/public/v0/openapi.json")).json()[
            "paths"
        ]["/item"]["get"]
        actual = await client.get("/api/public/v0/item")

    assert actual.json() == {"value": 1}
    assert actual.status_code == code
    primary = operation["responses"][str(code)]
    assert primary["description"] == "Successful Response"
    assert primary["content"]["application/json"]["schema"]["$ref"].endswith(
        "/Item"
    )


@pytest.mark.asyncio
async def test_custom_response_default_status_keeps_native_model() -> None:
    class Item(BaseModel):
        value: int

    class Problem(BaseModel):
        detail: str

    class AcceptedResponse(JSONResponse):
        def __init__(
            self,
            content: object,
            status_code: int = 202,
            background: BackgroundTask | None = None,
        ) -> None:
            super().__init__(
                content, status_code=status_code, background=background
            )

    @rest.query(
        response_class=AcceptedResponse,
        responses={"default": {"model": Problem}},
    )
    async def exposed_item(fail: bool = False) -> Item:
        if fail:
            raise HTTPException(202)
        return Item(value=1)

    class Public(Facade):
        item: Callable[..., Awaitable[Item]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        operation = (await client.get("/api/public/v0/openapi.json")).json()[
            "paths"
        ]["/item"]["get"]
        actual = await client.get("/api/public/v0/item")
    assert actual.status_code == 202
    assert operation["responses"]["202"]["content"]["application/json"][
        "schema"
    ]["$ref"].endswith("/Item")


@pytest.mark.asyncio
async def test_custom_500_response_overrides_string_key_from_application() -> (
    None
):
    @rest.get("/value", responses={"500": {"description": "Route error"}})
    async def exposed_value() -> int:
        return 1

    class Public(Facade):
        value: Callable[..., Awaitable[int]] = exposed_value

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.responses.update({"500": {"description": "Application error"}})
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert (
        schema["paths"]["/value"]["get"]["responses"]["500"]["description"]
        == "Route error"
    )


@pytest.mark.parametrize("application_key", [404, "404", 500, "500"])
@pytest.mark.parametrize("route_key_is_string", [False, True])
@pytest.mark.asyncio
async def test_response_descriptions_match_fastapi_for_integer_and_string_keys(
    application_key: int | str, route_key_is_string: bool
) -> None:
    code = int(application_key)
    route_key = str(code) if route_key_is_string else code
    route_responses = {route_key: {"description": "Route error"}}

    async def value() -> int:
        raise HTTPException(status_code=404)

    class Public(Facade):
        get = rest.get("/value", responses=route_responses)(value)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.responses = {
        application_key: {"description": "Application error"}
    }
    native_app = FastAPI(responses=app.router.responses)
    native_app.add_api_route(
        "/native", value, methods=["GET"], responses=route_responses
    )
    async with (
        AsyncClient(
            transport=ASGITransport(app=native_app), base_url="http://test"
        ) as native_client,
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        native = (await native_client.get("/openapi.json")).json()
        wrapped = (await client.get("/api/public/v0/openapi.json")).json()
    assert (
        wrapped["paths"]["/value"]["get"]["responses"][str(code)]
        == native["paths"]["/native"]["get"]["responses"][str(code)]
    )


@pytest.mark.asyncio
async def test_specific_inherited_response_precedes_route_wildcard() -> None:
    async def value() -> int:
        raise HTTPException(404)

    class Public(Facade):
        get = rest.get(
            "/value", responses={"4XX": {"description": "Other client error"}}
        )(value)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    responses: dict[int | str, dict[str, object]] = {
        404: {"description": "Specific response"}
    }
    app.router.responses = responses
    native_app = FastAPI(responses=app.router.responses)
    native_app.add_api_route(
        "/native",
        value,
        methods=["GET"],
        responses={"4XX": {"description": "Other client error"}},
    )
    async with (
        AsyncClient(
            transport=ASGITransport(app=native_app), base_url="http://test"
        ) as native,
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        expected = (await native.get("/openapi.json")).json()
        actual = (await client.get("/api/public/v0/openapi.json")).json()
    assert (
        actual["paths"]["/value"]["get"]["responses"]["404"]
        == expected["paths"]["/native"]["get"]["responses"]["404"]
    )
