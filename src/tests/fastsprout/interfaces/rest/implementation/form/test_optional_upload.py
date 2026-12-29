"""Optional schema uploads retain multipart validation and cleanup."""

from typing import Annotated

import pytest
from starlette.datastructures import UploadFile as NativeUploadFile

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError, Path
from fastsprout.interfaces.rest import REST, Body, File, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestREST


class DocumentUploadSchema(BaseSchema):
    title: str
    file: Path


type OptionalDocument = DocumentUploadSchema | None


@pytest.mark.parametrize("path", ["documents", "aliased"])
async def test_optional_upload_schema_uses_multipart(path: str) -> None:
    # given
    received: list[Path] = []

    @rest.post("/documents")
    async def upload(request: DocumentUploadSchema | None = None) -> str:
        if request is None:
            return "empty"
        received.append(request.file)
        return f"{request.title}: {request.file.read_text()}"

    @rest.post("/aliased")
    async def aliased(request: OptionalDocument = None) -> str:
        return await upload(request)

    class Public(Facade):
        documents = staticmethod(upload)
        aliased_documents = staticmethod(aliased)

    api = REST()
    api.include(Module(Public))

    # when
    direct = await upload(None)
    async with TestREST(api.asgi(Boot(api))) as client:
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
    assert len(received) == 1 and not received[0].exists()
    body = schema["paths"][f"/{path}"]["post"]["requestBody"]
    assert "multipart/form-data" in body["content"]
    assert not body.get("required", False)


async def test_required_nullable_upload() -> None:
    # given
    @rest.post()
    async def required(request: OptionalDocument) -> str:
        return "empty" if request is None else request.title

    class Public(Facade):
        required_document = staticmethod(required)

    api = REST()
    api.include(Module(Public))

    # when
    async with TestREST(api.asgi(Boot(api))) as client:
        empty = await client.post("/api/public/v0/required-document")
        result = await client.post(
            "/api/public/v0/required-document",
            data={"title": "Note"},
            files={"file": ("a.txt", b"hello")},
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert empty.status_code == 422
    assert result.status_code == 200 and result.json() == "Note"
    required_body = schema["paths"]["/required-document"]["post"]["requestBody"]
    assert required_body["required"] is True
    assert "multipart/form-data" in required_body["content"]


async def test_optional_upload_keeps_an_explicit_default(
    tmp_path: Path,
) -> None:
    # given
    file = tmp_path / "default.txt"
    file.write_bytes(b"default")
    default = DocumentUploadSchema(title="Default", file=file)

    @rest.post("/default")
    async def upload(request: DocumentUploadSchema | None = default) -> bool:
        return request is default

    class Public(Facade):
        document = staticmethod(upload)

    api = REST()
    api.include(Module(Public))

    # when
    async with TestREST(api.asgi(Boot(api))) as client:
        result = await client.post("/api/public/v0/default")

    # then
    assert result.status_code == 200 and result.json() is True
    assert file.read_bytes() == b"default"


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

    api = REST()
    api.include(Module(Public))

    # when
    async with TestREST(api.asgi(Boot(api))) as client:
        result = await client.post(
            "/api/public/v0/documents", files={"file": ("a.txt", b"hello")}
        )

    # then
    assert result.status_code == 422
    assert len(closed) == 1 and closed[0].file.closed


async def test_explicit_file_marker_accepts_optional_multipart_schema() -> None:
    # given
    @rest.post("/file")
    async def upload(
        request: Annotated[OptionalDocument, File()] = None,
    ) -> str:
        return "empty" if request is None else request.title

    class Public(Facade):
        document = upload

    api = REST()
    api.include(Module(Public))

    # when
    async with TestREST(api.asgi(Boot(api))) as client:
        empty = await client.post("/api/public/v0/file")
        result = await client.post(
            "/api/public/v0/file",
            data={"title": "Note"},
            files={"file": ("a.txt", b"hello")},
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert empty.json() == "empty"
    assert result.json() == "Note"
    body = schema["paths"]["/file"]["post"]["requestBody"]
    assert not body.get("required", False)
    reference = body["content"]["multipart/form-data"]["schema"]["$ref"]
    model = schema["components"]["schemas"][reference.rsplit("/", 1)[-1]]
    assert (
        model["properties"]["file"]["contentMediaType"]
        == "application/octet-stream"
    )
    assert set(model["required"]) == {"file", "title"}


async def test_mixed_union_keeps_json_body() -> None:
    # given
    class TitleSchema(BaseSchema):
        title: str

    @rest.post("/mixed")
    async def upload(request: TitleSchema | str | None = None) -> str:
        return request if isinstance(request, str) else "empty"

    class Public(Facade):
        document = staticmethod(upload)

    api = REST()
    api.include(Module(Public))

    # when
    async with TestREST(api.asgi(Boot(api))) as client:
        result = await client.post("/api/public/v0/mixed", json="note")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert result.status_code == 200 and result.json() == "note"
    body = schema["paths"]["/mixed"]["post"]["requestBody"]
    assert "application/json" in body["content"]


async def test_explicit_json_body_cannot_supply_a_server_path() -> None:
    @rest.post()
    async def upload(
        request: Annotated[OptionalDocument, Body()] = None,
    ) -> None:
        pass

    class Public(Facade):
        document = upload

    api = REST()
    api.include(Module(Public))
    with pytest.raises(FastSproutError, match="multipart"):
        async with TestREST(api.asgi(Boot(api))):
            pass


async def test_mixed_json_cannot_supply_a_server_path() -> None:
    @rest.post()
    async def upload(request: DocumentUploadSchema | str) -> None:
        pass

    class Public(Facade):
        document = upload

    api = REST()
    api.include(Module(Public))
    with pytest.raises(FastSproutError, match="multipart"):
        async with TestREST(api.asgi(Boot(api))):
            pass
