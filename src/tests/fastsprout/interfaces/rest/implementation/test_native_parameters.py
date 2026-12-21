from asyncio import Event, gather, wait_for
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Annotated, Literal

import pytest
from fastapi import Body, Cookie, Depends, FastAPI, Query, Request, Response
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class Payload(BaseModel):
    quantity: int


type PayloadBody = Payload
type QuantitiesBody = list[int]
type NativeRequest = Request


@pytest.mark.asyncio
async def test_default_routes_keep_aliased_complex_inputs_in_the_body() -> None:
    # given
    @rest.post()
    async def exposed_submit(
        request: NativeRequest, payload: PayloadBody
    ) -> dict[str, int | str]:
        return {"quantity": payload.quantity, "method": request.method}

    @rest.post()
    async def exposed_total(quantities: QuantitiesBody) -> int:
        return sum(quantities)

    class Public(Facade):
        submit: Callable[..., Awaitable[dict[str, int | str]]] = exposed_submit

        total: Callable[..., Awaitable[int]] = exposed_total

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        model = await client.post("/api/public/v0/submit", json={"quantity": 3})
        sequence = await client.post("/api/public/v0/total", json=[2, 4])
        invalid = await client.post("/api/public/v0/total", json=["wrong"])
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert model.status_code == sequence.status_code == 200
    assert model.json() == {"quantity": 3, "method": "POST"}
    assert sequence.json() == 6
    assert invalid.status_code == 422
    for path in ("/submit", "/total"):
        assert "requestBody" in schema["paths"][path]["post"]
        assert "parameters" not in schema["paths"][path]["post"]


@pytest.mark.asyncio
async def test_native_dependency_cache_respects_use_cache_and_request_boundaries() -> (
    None
):
    calls = 0

    async def dependency() -> int:
        nonlocal calls
        calls += 1
        return calls

    @rest.query
    async def exposed_values(
        first: Annotated[int, Depends(dependency)],
        cached: Annotated[int, Depends(dependency)],
        fresh: Annotated[int, Depends(dependency, use_cache=False)],
    ) -> list[int]:
        return [first, cached, fresh]

    class Public(Facade):
        values: Callable[..., Awaitable[list[int]]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        first = await client.get("/api/public/v0/values")
        second = await client.get("/api/public/v0/values")

    assert first.json() == [1, 1, 2]
    assert second.json() == [3, 3, 4]


@pytest.mark.asyncio
async def test_native_response_metadata_and_multiple_query_values() -> None:
    # given
    async def prepare(response: Response) -> Response:
        response.headers["x-dependency"] = "yes"
        response.set_cookie("dependency", "yes")
        return response

    async def process(
        response: Response,
        prepared: Annotated[Response, Depends(prepare)],
        session: Annotated[str, Cookie()],
        values: Annotated[list[int], Query(min_length=1)],
    ) -> dict[str, object]:
        response.status_code = 201
        response.headers["x-session"] = session
        response.set_cookie("processed", "yes")
        return {"total": sum(values), "same_response": response is prepared}

    native = FastAPI()
    native.post("/process")(process)
    exposed_process = rest.post("/process")(process)

    class Public(Facade):
        process: Callable[..., Awaitable[dict[str, object]]] = exposed_process

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    url = "http://test"
    headers = {"cookie": "session=abc"}

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=url) as client,
        AsyncClient(transport=ASGITransport(app=native), base_url=url) as ref,
    ):
        result = await client.post(
            "/api/public/v0/process?values=2&values=3", headers=headers
        )
        invalid = await client.post("/api/public/v0/process?values=2")
        expected = await ref.post("/process?values=2&values=3", headers=headers)
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert result.status_code == expected.status_code == 201
    assert result.json() == expected.json()
    assert result.json() == {"total": 5, "same_response": True}
    assert result.headers["x-session"] == expected.headers["x-session"] == "abc"
    assert result.cookies["processed"] == expected.cookies["processed"] == "yes"
    assert result.headers["x-dependency"] == expected.headers["x-dependency"]
    assert result.cookies["dependency"] == expected.cookies["dependency"]
    assert invalid.status_code == 422
    assert {
        parameter["in"]
        for parameter in schema["paths"]["/process"]["post"]["parameters"]
    } == {"query", "cookie"}


@pytest.mark.asyncio
async def test_service_first_parameter_uses_annotated_validation() -> None:
    # given
    class PriceRequestSchema(BaseSchema):
        quantity: Annotated[int, Field(gt=0)]

    class PriceSchema(BaseSchema):
        amount: Decimal

    @rest
    class PricesService:
        @rest.query
        async def calculate(
            self, request: Annotated[PriceRequestSchema, Query()]
        ) -> PriceSchema:
            return PriceSchema(amount=Decimal("12") * request.quantity)

    class Public(Facade):
        prices: PricesService

        def __init__(self) -> None:
            self.prices = PricesService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        result = await client.get("/api/public/v0/prices?quantity=2")
        invalid = await client.get("/api/public/v0/prices?quantity=0")

    # then
    assert result.status_code == 200
    assert result.json() == {"amount": "24"}
    assert invalid.status_code == 422


@pytest.mark.asyncio
async def test_native_discriminated_request_and_response_models() -> None:
    class Cat(BaseModel):
        kind: Literal["cat"]
        lives: int

    class Dog(BaseModel):
        kind: Literal["dog"]
        trained: bool

    @rest.post("/pets")
    async def exposed_create(
        pet: Annotated[Cat | Dog, Body(discriminator="kind")],
    ) -> Cat | Dog:
        return pet

    class Public(Facade):
        create: Callable[..., Awaitable[Cat | Dog]] = exposed_create

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        created = await client.post(
            "/api/public/v0/pets", json={"kind": "cat", "lives": 9}
        )
        invalid = await client.post(
            "/api/public/v0/pets", json={"kind": "cat", "trained": True}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert created.json() == {"kind": "cat", "lives": 9}
    assert invalid.status_code == 422
    body = schema["paths"]["/pets"]["post"]["requestBody"]["content"]
    assert (
        body["application/json"]["schema"]["discriminator"]["propertyName"]
        == "kind"
    )
    response = schema["paths"]["/pets"]["post"]["responses"]["200"]
    assert len(response["content"]["application/json"]["schema"]["anyOf"]) == 2


@pytest.mark.asyncio
async def test_native_dependency_cache_isolated_between_concurrent_requests() -> (
    None
):
    gate = Event()
    calls = 0

    async def dependency() -> int:
        nonlocal calls
        calls += 1
        current = calls
        if calls == 2:
            gate.set()
        await gate.wait()
        return current

    @rest.query
    async def exposed_values(
        first: Annotated[int, Depends(dependency)],
        second: Annotated[int, Depends(dependency)],
    ) -> list[int]:
        return [first, second]

    class Public(Facade):
        values: Callable[..., Awaitable[list[int]]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        responses = await wait_for(
            gather(*(client.get("/api/public/v0/values") for _ in range(2))),
            timeout=5,
        )

    assert sorted(response.json() for response in responses) == [[1, 1], [2, 2]]
    assert calls == 2
