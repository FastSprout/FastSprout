"""REST actions exchange local paths with callers and files over HTTP."""

from inspect import Parameter

import pytest
from fastapi import UploadFile
from pydantic import field_validator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError, Path
from fastsprout.interfaces.rest import REST, rest
from fastsprout.interfaces.rest.implementation.path_validation import (
    prepare_parameter,
)
from fastsprout.interfaces.rest.implementation.responses import attachment
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestREST


async def test_round_trip_path(tmp_path: Path) -> None:
    # given
    received: list[Path] = []

    @rest.post()
    async def download(document: Path) -> Path:
        received.append(document)
        return document

    class Public(Facade):
        document = download

    api = REST()
    api.include(Module(Public))
    local = tmp_path / "local.txt"
    data = b"binary\x00" * 20000
    local.write_bytes(data)

    # when
    assert await download(local) is local
    async with TestREST(api.asgi(Boot(api))) as client:
        url = "/api/public/v0/document"
        response = await client.post(
            url, files={"document": ("../note.bin", data)}
        )
        invalid = await client.post(url, data={"document": str(local)})
        unsafe = await client.post(url, files={"document": ("..", b"bad")})
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert response.status_code == 200 and response.content == data
    assert (
        response.headers["content-disposition"]
        == 'attachment; filename="note.bin"'
    )
    assert invalid.status_code == unsafe.status_code == 422
    assert len(received) == 2 and received[1].name == "note.bin"
    assert not received[1].parent.exists() and local.exists()
    operation = schema["paths"]["/document"]["post"]
    assert "multipart/form-data" in operation["requestBody"]["content"]
    assert operation["responses"]["200"]["content"] == {
        "application/octet-stream": {
            "schema": {"type": "string", "format": "binary"}
        }
    }


@pytest.mark.parametrize(
    "annotation", [UploadFile, UploadFile | None, list[UploadFile]]
)
def test_reject_native_upload_annotation(annotation: object) -> None:
    parameter = Parameter("file", Parameter.KEYWORD_ONLY, annotation=annotation)
    with pytest.raises(FastSproutError, match=r"fastsprout\.core\.Path"):
        prepare_parameter(parameter)


def test_recursive_request_remains_json() -> None:
    class NodeSchema(BaseSchema):
        children: list["NodeSchema"]

    parameter = Parameter("node", Parameter.KEYWORD_ONLY, annotation=NodeSchema)
    assert prepare_parameter(parameter).annotation is NodeSchema


def test_download_rejects_an_untyped_string_result() -> None:
    with pytest.raises(FastSproutError, match="Expected Path, got str"):
        attachment("not-a-path", None)


async def test_schema_validator_receives_temporary_paths() -> None:
    # given
    seen: list[Path] = []

    class DocumentSchema(BaseSchema):
        title: str
        attachments: list[Path] | None = None

        @field_validator("attachments")
        @classmethod
        def validate_files(cls, paths: list[Path]) -> list[Path]:
            seen.extend(paths)
            raise ValueError("Invalid attachment")

    @rest.post()
    async def validate(request: DocumentSchema) -> None:
        assert request.attachments is None

    class Public(Facade):
        submit = validate

    api = REST()
    api.include(Module(Public))

    # when
    async with TestREST(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/public/v0/submit",
            data={"title": "Note"},
            files={"attachments": ("a.txt", b"content")},
        )

    # then
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "attachments"]
    assert len(seen) == 1 and not seen[0].exists()
