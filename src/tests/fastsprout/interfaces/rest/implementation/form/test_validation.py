from collections.abc import Awaitable, Callable
from typing import Annotated
from urllib.parse import urlencode

import pytest
from fastapi import FastAPI, Form
from httpx import ASGITransport, AsyncClient
from pydantic import (
    AliasChoices,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
)

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.core import Path as FilePath
from fastsprout.interfaces.rest import REST, Path, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestREST


@pytest.mark.asyncio
async def test_form_schema_validation_matches_fastapi() -> None:
    # given
    class RegistrationSchema(BaseSchema):
        model_config = ConfigDict(extra="forbid")

        username: str = Field(alias="user-name", min_length=2)
        age: int = Field(ge=18)
        tags: list[str] = Field(default_factory=list)

    async def register(
        form: Annotated[RegistrationSchema, Form()],
    ) -> RegistrationSchema:
        return form

    class Public(Facade):
        registration = rest.post("/register")(register)

    native = FastAPI()
    native.post("/register")(register)
    api = REST()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    cases = (
        [("user-name", "Ann"), ("age", "20"), ("tags", "a"), ("tags", "b")],
        [("user-name", "A"), ("age", "17")],
        [("age", "20")],
        [("user-name", "Ann"), ("age", "20"), ("extra", "x")],
    )
    headers = {"content-type": "application/x-www-form-urlencoded"}

    # when
    results = []
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        for fields in cases:
            body = urlencode(fields)
            actual = await client.post(
                "/api/public/v0/register", content=body, headers=headers
            )
            expected = await reference.post(
                "/register", content=body, headers=headers
            )
            results.append((actual, expected))
        actual_schema = (await client.get("/api/public/v0/openapi.json")).json()
        native_schema = (await reference.get("/openapi.json")).json()

    # then
    assert [response.status_code for response, _ in results] == [
        200,
        422,
        422,
        422,
    ]
    assert all(
        (actual.status_code, actual.json())
        == (expected.status_code, expected.json())
        for actual, expected in results
    )
    assert (
        actual_schema["paths"]["/register"]["post"]["requestBody"]
        == (native_schema["paths"]["/register"]["post"]["requestBody"])
    )
    assert (
        actual_schema["components"]["schemas"]["RegistrationSchema"]
        == (native_schema["components"]["schemas"]["RegistrationSchema"])
    )


async def test_optional_upload_preserves_field_metadata_and_validators() -> (
    None
):
    # given
    observed: list[object] = []

    class DocumentUploadSchema(BaseSchema):
        title: str
        file: FilePath

    def observe(value: object) -> object:
        observed.append(value)
        return value

    @rest.post("/documents")
    async def upload(
        request: Annotated[
            DocumentUploadSchema | None,
            Field(
                title="Document",
                description="Original description",
                json_schema_extra={"x-source": "file"},
            ),
            Field(
                description="An optional document",
                json_schema_extra={"x-ui": "upload"},
            ),
            BeforeValidator(observe),
        ] = None,
    ) -> str:
        return "empty" if request is None else request.title

    @rest.post("/required")
    async def required(
        request: Annotated[
            DocumentUploadSchema, Field(description="Required document")
        ],
    ) -> str:
        return request.title

    class Public(Facade):
        document = staticmethod(upload)
        required_document = staticmethod(required)

    api = REST()
    api.include(Module(Public))

    # when
    async with TestREST(api.asgi(Boot(api))) as client:
        empty = await client.post("/api/public/v0/documents")
        uploaded = await client.post(
            "/api/public/v0/documents",
            data={"title": "Note"},
            files={"file": ("a.txt", b"hello")},
        )
        required_result = await client.post(
            "/api/public/v0/required",
            data={"title": "Note"},
            files={"file": ("a.txt", b"hello")},
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert empty.json() == "empty"
    assert uploaded.json() == "Note"
    assert required_result.json() == "Note"
    assert len(observed) == 1 and isinstance(observed[0], dict)
    body = schema["paths"]["/documents"]["post"]["requestBody"]
    model = body["content"]["multipart/form-data"]["schema"]
    assert model["description"] == "An optional document"
    assert model["title"] == "Document"
    assert model["x-source"] == "file"
    assert model["x-ui"] == "upload"
    body = schema["paths"]["/required"]["post"]["requestBody"]
    model = body["content"]["multipart/form-data"]["schema"]
    assert model["description"] == "Required document"


@pytest.mark.asyncio
async def test_generated_path_respects_fastapi_alias() -> None:
    # given
    @rest.query
    async def exposed_item(item_id: Annotated[int, Path(alias="id")]) -> int:
        return item_id

    @rest.query
    async def exposed_product(product_id: int = Path(alias="id")) -> int:
        return product_id

    @rest.get("/explicit/{id}")
    async def exposed_explicit(
        item_id: Annotated[int, Path(alias="id")],
    ) -> int:
        return item_id

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

        product: Callable[..., Awaitable[int]] = exposed_product

        explicit: Callable[..., Awaitable[int]] = exposed_explicit

    api = REST()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item/42")
        product = await client.get("/api/public/v0/product/43")
        explicit = await client.get("/api/public/v0/explicit/44")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert response.status_code == 200
    assert response.json() == 42
    assert product.status_code == 200
    assert product.json() == 43
    assert explicit.status_code == 200
    assert explicit.json() == 44
    assert "/item/{id}" in schema["paths"]


def checked_form_count(value: int) -> int:
    if value > 5:
        raise ValueError("Too many items")
    return value


@pytest.mark.asyncio
@pytest.mark.parametrize("alias", ["itemCount", "countValue", "count"])
async def test_patch_form_error_uses_selected_validation_alias(
    alias: str,
) -> None:
    class Item(BaseModel):
        model_config = ConfigDict(validate_by_name=True)
        count: int = Field(
            validation_alias=AliasChoices("itemCount", "countValue")
        )

        @field_validator("count")
        @classmethod
        def limit_count(cls, value: int) -> int:
            return checked_form_count(value)

    @rest
    class ItemsService:
        @rest.query
        async def read(self, item_id: int) -> Item:
            return Item(count=1)

        @rest.patch("/items/{item_id}")
        async def update(
            self, item_id: int, item: Annotated[Item, Form()]
        ) -> Item:
            return item

    class PublicItems(Facade):
        items: ItemsService

        def __init__(self) -> None:
            self.items = ItemsService()

    api = REST()
    api.include(Module(PublicItems))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        patch = await client.patch(
            "/api/public-items/v0/items/1", data={alias: "9"}
        )

    assert patch.status_code == 422
    assert patch.json()["detail"][0]["loc"][-1] == alias
