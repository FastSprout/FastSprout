"""Header names retain their native FastAPI conversion rules."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Header
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import UUID, BaseSchema, Field
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


async def test_header_conversion_matches_native_fastapi() -> None:
    async def native_headers(
        raw_name: Annotated[str, Header(convert_underscores=False)],
        normal_name: Annotated[str, Header()],
        custom_name: Annotated[str, Header(alias="X-Custom")],
    ) -> list[str]:
        return [raw_name, normal_name, custom_name]

    exposed_headers = rest.get("/headers")(native_headers)

    class Public(Facade):
        headers: Callable[..., Awaitable[list[str]]] = exposed_headers

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.get("/native-headers")(native_headers)
    headers = {"raw_name": "raw", "normal-name": "normal", "X-Custom": "custom"}
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        native = await client.get("/native-headers", headers=headers)
        generated = await client.get("/api/public/v0/headers", headers=headers)
        missing_native = await client.get("/native-headers")
        missing_generated = await client.get("/api/public/v0/headers")
        native_schema = app.openapi()
        generated_schema = (
            await client.get("/api/public/v0/openapi.json")
        ).json()

    assert native.status_code == generated.status_code == 200
    assert native.json() == generated.json() == ["raw", "normal", "custom"]
    assert missing_native.status_code == missing_generated.status_code == 422
    assert missing_native.json() == missing_generated.json()
    expected = native_schema["paths"]["/native-headers"]["get"]["parameters"]
    actual = generated_schema["paths"]["/headers"]["get"]["parameters"]
    assert actual == expected


class RequestHeadersSchema(BaseSchema):
    x_request_id: Field[UUID] = Field(alias="x-request-id")


class HeaderResultSchema(BaseSchema):
    request_id: UUID


class TestHeaderSchema:
    async def test_explicit_alias_matches_native_fastapi(self) -> None:
        # given
        async def native_headers(
            headers: Annotated[RequestHeadersSchema, Header()],
        ) -> HeaderResultSchema:
            return HeaderResultSchema(request_id=headers.x_request_id)

        class Public(Facade):
            headers = staticmethod(rest.get("/headers")(native_headers))

        api = Rest()
        api.include(Module(Public))
        app = api.asgi(Boot(api))
        app.get("/native-headers")(native_headers)
        headers = {"X-Request-ID": "00000000-0000-4000-8000-000000000001"}

        # when
        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            native = await client.get("/native-headers", headers=headers)
            generated = await client.get(
                "/api/public/v0/headers", headers=headers
            )
            missing_native = await client.get("/native-headers")
            missing_generated = await client.get("/api/public/v0/headers")
            native_schema = app.openapi()
            generated_schema = (
                await client.get("/api/public/v0/openapi.json")
            ).json()

        # then
        assert native.status_code == generated.status_code == 200
        assert (
            native.json()
            == generated.json()
            == {"requestId": headers["X-Request-ID"]}
        )
        assert (
            missing_native.status_code == missing_generated.status_code == 422
        )
        assert missing_native.json() == missing_generated.json()
        expected = native_schema["paths"]["/native-headers"]["get"][
            "parameters"
        ]
        actual = generated_schema["paths"]["/headers"]["get"]["parameters"]
        assert actual == expected
