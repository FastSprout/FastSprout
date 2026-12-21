from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, Header
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import HTTPException, Query, Rest, rest
from fastsprout.interfaces.rest.declaration import RouteOptions
from fastsprout.modular import Facade, Module


async def require_token(x_token: str = Header()) -> None:
    pass


class PriceRequestSchema(BaseSchema):
    quantity: int


class PriceSchema(BaseSchema):
    amount: int


class HealthSchema(BaseSchema):
    healthy: bool


@rest(tags=["prices"], dependencies=[Depends(require_token)], deprecated=True)
class PricesService:
    @rest.query(
        summary="Calculate price",
        tags=["quotes"],
        deprecated=False,
        responses={418: {"description": "No coffee"}},
        operation_id="calculate_price",
        name="quote",
        response_description="Calculated price",
        openapi_extra={"x-source": "prices"},
    )
    async def calculate(
        self, request: Annotated[PriceRequestSchema, Query()]
    ) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)

    @rest.get("/prices/health", include_in_schema=False, dependencies=[])
    async def health(self) -> HealthSchema:
        return HealthSchema(healthy=True)


class PricesFacade(Facade):
    prices: PricesService

    def __init__(self) -> None:
        self.prices = PricesService()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("both", ["authorize", "authorize", "audit"]),
        ("empty", ["authorize", "authorize"]),
        ("none", ["authorize", "authorize"]),
    ],
)
async def test_method_dependencies_keep_service_authorization(
    mode: str, expected: list[str]
) -> None:
    # given
    calls: list[str] = []

    async def authorize(token: Annotated[str | None, Header()] = None) -> None:
        calls.append("authorize")
        if token != "valid":
            raise HTTPException(status_code=401)

    async def audit() -> None:
        calls.append("audit")

    dependencies = {"both": [Depends(audit)], "empty": [], "none": None}[mode]

    @rest(dependencies=[Depends(authorize)])
    class CatalogService:
        @rest.get("/price", dependencies=dependencies)
        async def price(self) -> int:
            return 12

    class Public(Facade):
        catalog: CatalogService

    api = Rest()
    api.include(Module(Public))

    # when
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        denied = await client.get("/api/public/v0/price")
        allowed = await client.get(
            "/api/public/v0/price", headers={"token": "valid"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert denied.status_code == 401
    assert allowed.json() == 12
    assert calls == expected
    assert schema["paths"]["/price"]["get"]["parameters"][0]["name"] == "token"


@pytest.mark.asyncio
async def test_none_route_options_match_native_fastapi() -> None:
    options: RouteOptions = {"tags": None, "responses": None}

    async def item() -> int:
        return 7

    class Public(Facade):
        read = rest.get("/item", **options)(item)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    native.add_api_route("/item", item, methods=["GET"], **options)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        result = await client.get("/api/public/v0/item")
        operation = (await client.get("/api/public/v0/openapi.json")).json()[
            "paths"
        ]["/item"]["get"]
    expected = native.openapi()["paths"]["/item"]["get"]
    assert result.json() == 7
    assert operation.get("tags") == expected.get("tags")
    actual_response = operation["responses"]["200"]
    expected_response = expected["responses"]["200"]
    assert actual_response["description"] == expected_response["description"]
    assert (
        actual_response["content"]["application/json"]["schema"]["type"]
        == (expected_response["content"]["application/json"]["schema"]["type"])
    )


@pytest.mark.asyncio
async def test_route_metadata_matches_native_fastapi() -> None:
    options: RouteOptions = {
        "tags": ["inventory"],
        "summary": "Read item",
        "description": "Read an item by key.",
        "response_description": "The item",
        "responses": {404: {"description": "Missing item"}},
        "deprecated": True,
        "operation_id": "read_item",
        "name": "read_item",
        "openapi_extra": {"x-category": "inventory"},
    }

    async def item(key: int) -> int:
        return key

    class Public(Facade):
        read = rest.get("/items/{key}", **options)(item)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    native.add_api_route("/items/{key}", item, methods=["GET"], **options)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        actual = (await client.get("/api/public/v0/openapi.json")).json()[
            "paths"
        ]["/items/{key}"]["get"]
        result = await client.get("/api/public/v0/items/7")
        path = str(app.url_path_for("read_item", key=7))
    expected = native.openapi()["paths"]["/items/{key}"]["get"]
    for key in (
        "tags",
        "summary",
        "description",
        "deprecated",
        "operationId",
        "parameters",
        "x-category",
    ):
        assert actual[key] == expected[key]
    assert actual["responses"]["200"] == expected["responses"]["200"]
    assert actual["responses"]["404"] == expected["responses"]["404"]
    assert result.json() == 7
    assert path == "/api/public/v0/items/7"


@pytest.mark.asyncio
async def test_route_configuration_inherits_and_overrides() -> None:
    async def serve(app: FastAPI) -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            schema = (await client.get("/api/prices/v0/openapi.json")).json()
            operation = schema["paths"]["/prices/calculate"]["get"]
            assert operation["tags"] == ["quotes"]
            assert operation["summary"] == "Calculate price"
            assert operation["operationId"] == "calculate_price"
            assert (
                operation["responses"]["200"]["description"]
                == "Calculated price"
            )
            assert (
                str(app.url_path_for("quote"))
                == "/api/prices/v0/prices/calculate"
            )
            assert operation["responses"]["418"]["description"] == "No coffee"
            assert operation["x-source"] == "prices"
            assert operation.get("deprecated") is not True
            assert "/prices/health" not in schema["paths"]
            assert (
                await client.get("/api/prices/v0/prices/health")
            ).status_code == 422
            assert (
                await client.get(
                    "/api/prices/v0/prices/health", headers={"x-token": "yes"}
                )
            ).json() == {"healthy": True}
            assert (
                await client.get("/api/prices/v0/prices/calculate?quantity=2")
            ).status_code == 422
            response = await client.get(
                "/api/prices/v0/prices/calculate?quantity=2",
                headers={"x-token": "yes"},
            )
            assert response.json() == {"amount": 24}

    api = Rest(serve=serve)
    api.include(Module(PricesFacade))
    await Boot(api).run()
