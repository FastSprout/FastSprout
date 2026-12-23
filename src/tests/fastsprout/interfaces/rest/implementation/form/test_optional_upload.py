"""Optional schema uploads retain multipart validation and cleanup."""

from io import BytesIO
from typing import Annotated

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.datastructures import UploadFile as NativeUploadFile

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Body, File, Rest, UploadFile, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class DocumentUploadSchema(BaseSchema):
    title: str
    file: UploadFile


type OptionalDocument = DocumentUploadSchema | None


@pytest.mark.parametrize("path", ["documents", "aliased"])
async def test_optional_upload_schema_uses_multipart(path: str) -> None:
    # given
    received: list[UploadFile] = []

    @rest.post("/documents")
    async def upload(request: DocumentUploadSchema | None = None) -> str:
        if request is None:
            return "empty"
        received.append(request.file)
        return f"{request.title}: {(await request.file.read()).decode()}"

    @rest.post("/aliased")
    async def aliased(request: OptionalDocument = None) -> str:
        return await upload(request)

    class Public(Facade):
        documents = staticmethod(upload)
        aliased_documents = staticmethod(aliased)

    api = Rest()
    api.include(Module(Public))

    # when
    direct = await upload(None)
    async with TestRest(api.asgi(Boot(api))) as client:
        url = f"/api/public/v0/{path}"
        empty = await client.post(url)
        upload_result = await client.post(
            url, data={"title": "Note"}, files={"file": ("a.txt", b"hello")}
        )
        invalid = await client.post(url, data={"title": "Note"})
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert direct == "empty"
    assert empty.status_code == 200
    assert empty.json() == "empty"
    assert upload_result.status_code == 200
    assert upload_result.json() == "Note: hello"
    assert invalid.status_code == 422
    assert len(received) == 1 and received[0].file.closed
    body = schema["paths"][f"/{path}"]["post"]["requestBody"]
    assert "multipart/form-data" in body["content"]
    assert not body.get("required", False)


async def test_required_nullable_upload_and_explicit_json_body() -> None:
    # given
    @rest.post()
    async def required(request: OptionalDocument) -> str:
        return "empty" if request is None else request.title

    @rest.post("/explicit")
    async def explicit(
        request: Annotated[OptionalDocument, Body()] = None,
    ) -> str:
        return "empty" if request is None else request.title

    class Public(Facade):
        required_document = staticmethod(required)
        explicit_document = staticmethod(explicit)

    api = Rest()
    api.include(Module(Public))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        empty = await client.post("/api/public/v0/required-document")
        result = await client.post(
            "/api/public/v0/required-document",
            data={"title": "Note"},
            files={"file": ("a.txt", b"hello")},
        )
        explicit_empty = await client.post("/api/public/v0/explicit")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert empty.status_code == 422
    assert result.status_code == 200 and result.json() == "Note"
    assert explicit_empty.status_code == 200
    assert explicit_empty.json() == "empty"
    required_body = schema["paths"]["/required-document"]["post"]["requestBody"]
    assert required_body["required"] is True
    assert "multipart/form-data" in required_body["content"]
    explicit_body = schema["paths"]["/explicit"]["post"]["requestBody"]
    assert "application/json" in explicit_body["content"]


async def test_optional_upload_keeps_an_explicit_default() -> None:
    # given
    file = UploadFile(BytesIO(b"default"), filename="default.txt")
    default = DocumentUploadSchema(title="Default", file=file)

    @rest.post("/default")
    async def upload(request: DocumentUploadSchema | None = default) -> bool:
        return request is default

    class Public(Facade):
        document = staticmethod(upload)

    api = Rest()
    api.include(Module(Public))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        result = await client.post("/api/public/v0/default")
        closed = file.file.closed
    await file.close()

    # then
    assert result.status_code == 200 and result.json() is True
    assert closed is False


async def test_invalid_optional_upload_closes_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    closed: list[NativeUploadFile] = []
    original_close = NativeUploadFile.close

    async def close(file: NativeUploadFile) -> None:
        await original_close(file)
        closed.append(file)

    monkeypatch.setattr(NativeUploadFile, "close", close)

    @rest.post("/documents")
    async def upload(request: DocumentUploadSchema | None = None) -> str:
        return "empty" if request is None else request.title

    class Public(Facade):
        document = staticmethod(upload)

    api = Rest()
    api.include(Module(Public))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        result = await client.post(
            "/api/public/v0/documents", files={"file": ("a.txt", b"hello")}
        )

    # then
    assert result.status_code == 422
    assert len(closed) == 1 and closed[0].file.closed


async def test_explicit_file_marker_keeps_native_fastapi_behavior() -> None:
    # given
    async def upload(
        request: Annotated[OptionalDocument, File()] = None,
    ) -> str:
        return "empty" if request is None else request.title

    native = FastAPI()
    native.post("/file")(upload)
    exposed = rest.post("/file")(upload)

    class Public(Facade):
        document = staticmethod(exposed)

    api = Rest()
    api.include(Module(Public))

    # when
    async with (
        TestRest(api.asgi(Boot(api))) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as ref,
    ):
        empty = await client.post("/api/public/v0/file")
        expected_empty = await ref.post("/file")
        result = await client.post(
            "/api/public/v0/file",
            data={"title": "Note"},
            files={"file": ("a.txt", b"hello")},
        )
        expected = await ref.post(
            "/file", data={"title": "Note"}, files={"file": ("a.txt", b"hello")}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        native_schema = (await ref.get("/openapi.json")).json()

    # then
    assert (empty.status_code, empty.json()) == (
        expected_empty.status_code,
        expected_empty.json(),
    )
    assert (result.status_code, result.json()) == (
        expected.status_code,
        expected.json(),
    )
    body = schema["paths"]["/file"]["post"]["requestBody"]
    native_body = native_schema["paths"]["/file"]["post"]["requestBody"]
    assert body.get("required") == native_body.get("required")
    reference = body["content"]["multipart/form-data"]["schema"]["$ref"]
    native_reference = native_body["content"]["multipart/form-data"]["schema"][
        "$ref"
    ]
    model = schema["components"]["schemas"][reference.rsplit("/", 1)[-1]]
    native_model = native_schema["components"]["schemas"][
        native_reference.rsplit("/", 1)[-1]
    ]
    assert model["properties"] == native_model["properties"]
    assert model.get("required") == native_model.get("required")


async def test_mixed_union_keeps_json_body() -> None:
    # given
    @rest.post("/mixed")
    async def upload(request: DocumentUploadSchema | str | None = None) -> str:
        return request if isinstance(request, str) else "empty"

    class Public(Facade):
        document = staticmethod(upload)

    api = Rest()
    api.include(Module(Public))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        result = await client.post("/api/public/v0/mixed", json="note")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert result.status_code == 200 and result.json() == "note"
    body = schema["paths"]["/mixed"]["post"]["requestBody"]
    assert "application/json" in body["content"]
