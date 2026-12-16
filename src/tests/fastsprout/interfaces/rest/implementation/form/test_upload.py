from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import nullcontext
from typing import Annotated

import pytest
from fastapi import BackgroundTasks, FastAPI, File, Form, UploadFile
from httpx import ASGITransport, AsyncClient
from starlette.responses import StreamingResponse

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest import UploadFile as ActionUploadFile
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

type OptionalUpload = UploadFile | None
type RepeatedUploads = list[UploadFile]
type FormValue[T] = Annotated[T, Form()]
type FormTitle = FormValue[str]
type Attachment = Annotated[UploadFile, File(alias="attachment")]
type UploadAttachment = Attachment


async def upload(file: OptionalUpload) -> str:
    assert file is not None
    return (await file.read()).decode()


async def upload_many(files: RepeatedUploads) -> list[str]:
    return [(await file.read()).decode() for file in files]


async def test_action_upload_types_infer_multipart() -> None:
    # given
    class DocumentUploadSchema(BaseSchema):
        title: str
        files: list[UploadFile]

    class DocumentSchema(BaseSchema):
        title: str
        contents: list[str]

    received: list[ActionUploadFile] = []

    @rest.post("/files")
    async def create_file(file: ActionUploadFile) -> DocumentSchema:
        received.append(file)
        return DocumentSchema(
            title=file.filename or "", contents=[(await file.read()).decode()]
        )

    @rest.post("/documents")
    async def create(request: DocumentUploadSchema) -> DocumentSchema:
        contents = [(await file.read()).decode() for file in request.files]
        return DocumentSchema(title=request.title, contents=contents)

    class Public(Facade):
        documents = create
        files = create_file

    api = Rest()
    api.include(Module(Public))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        single = await client.post(
            "/api/public/v0/files", files={"file": ("note.txt", b"one")}
        )
        response = await client.post(
            "/api/public/v0/documents",
            data={"title": "Notes"},
            files=[("files", ("a.txt", b"one")), ("files", ("b.txt", b"two"))],
        )
        invalid = await client.post(
            "/api/public/v0/documents", data={"title": "Notes"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert single.status_code == 200
    assert single.json() == {"title": "note.txt", "contents": ["one"]}
    assert isinstance(received[0], ActionUploadFile) and received[0].file.closed
    assert response.status_code == 200
    assert response.json() == {"title": "Notes", "contents": ["one", "two"]}
    assert invalid.status_code == 422
    for path in ("/documents", "/files"):
        operation = schema["paths"][path]["post"]
        assert "multipart/form-data" in operation["requestBody"]["content"]


@pytest.mark.asyncio
async def test_generated_path_keeps_native_implicit_file_upload() -> None:
    # given
    @rest.post()
    async def exposed_submit(file: OptionalUpload) -> str:
        return await upload(file)

    @rest.post()
    async def exposed_submit_many(files: RepeatedUploads) -> list[str]:
        return await upload_many(files)

    class Public(Facade):
        submit: Callable[..., Awaitable[str]] = exposed_submit

        submit_many: Callable[..., Awaitable[list[str]]] = exposed_submit_many

    native = FastAPI()
    native.post("/submit")(upload)
    native.post("/submit-many")(upload_many)
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as native_client,
    ):
        files = {"file": ("note.txt", b"hello")}
        actual = await client.post("/api/public/v0/submit", files=files)
        expected = await native_client.post("/submit", files=files)
        uploads = [("files", ("a.txt", b"one")), ("files", ("b.txt", b"two"))]
        multiple = await client.post(
            "/api/public/v0/submit-many", files=uploads
        )
        native_multiple = await native_client.post(
            "/submit-many", files=uploads
        )
        invalid = await client.post("/api/public/v0/submit")
        native_invalid = await native_client.post("/submit")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert actual.status_code == expected.status_code == 200
    assert actual.json() == expected.json() == "hello"
    assert multiple.status_code == native_multiple.status_code == 200
    assert multiple.json() == native_multiple.json() == ["one", "two"]
    assert invalid.status_code == native_invalid.status_code == 422
    assert invalid.json() == native_invalid.json()
    for path in ("/submit", "/submit-many"):
        operation = schema["paths"][path]["post"]
        assert "multipart/form-data" in operation["requestBody"]["content"]
        assert "parameters" not in operation


@pytest.mark.asyncio
async def test_multipart_form_and_file() -> None:
    # given
    @rest.post()
    async def exposed_upload(
        title: FormTitle,
        file: UploadAttachment,
    ) -> dict[str, str]:
        return {"title": title, "content": (await file.read()).decode()}

    class Public(Facade):
        upload: Callable[..., Awaitable[dict[str, str]]] = exposed_upload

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
        response = await client.post(
            "/api/public/v0/upload",
            data={"title": "note"},
            files={"attachment": ("note.txt", b"hello")},
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert response.status_code == 200
    assert response.json() == {"title": "note", "content": "hello"}
    operation = schema["paths"]["/upload"]["post"]
    assert "multipart/form-data" in operation["requestBody"]["content"]


@pytest.mark.asyncio
async def test_multiple_uploaded_files_are_closed_after_response() -> None:
    # given
    received: list[UploadFile] = []

    @rest.post("/upload")
    async def exposed_upload(
        files: Annotated[list[UploadFile], File()],
        labels: Annotated[list[str], Form()],
    ) -> dict[str, object]:
        received.extend(files)
        return {
            "content": [(await file.read()).decode() for file in files],
            "labels": labels,
        }

    class Public(Facade):
        upload: Callable[..., Awaitable[dict[str, object]]] = exposed_upload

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
        response = await client.post(
            "/api/public/v0/upload",
            files=[
                ("files", ("first.txt", b"one")),
                ("files", ("second.txt", b"two")),
                ("labels", (None, "first")),
                ("labels", (None, "second")),
            ],
        )

    # then
    assert response.status_code == 200
    assert response.json() == {
        "content": ["one", "two"],
        "labels": ["first", "second"],
    }
    assert len(received) == 2
    assert all(file.file.closed for file in received)


def finish_upload(
    events: list[tuple[str, bool]], file: UploadFile, fail: bool
) -> None:
    events.append(("background", file.file.closed))
    if fail:
        raise RuntimeError("background failed")


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [False, True])
async def test_uploaded_file_lifetime_matches_fastapi_for_streaming(
    fail: bool,
) -> None:
    events: list[tuple[str, bool]] = []
    received: list[UploadFile] = []

    async def handle_upload(
        background: BackgroundTasks, file: Annotated[UploadFile, File()]
    ) -> StreamingResponse:
        received.append(file)

        async def chunks() -> AsyncIterator[bytes]:
            events.append(("stream", file.file.closed))
            yield await file.read()

        background.add_task(finish_upload, events, file, fail)
        return StreamingResponse(chunks(), background=background)

    class Public(Facade):
        upload = rest.post("/upload")(handle_upload)

    native = FastAPI()
    native.post("/upload")(handle_upload)
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async with app.router.lifespan_context(app):
        for server, path in (
            (native, "/upload"),
            (app, "/api/public/v0/upload"),
        ):
            async with AsyncClient(
                transport=ASGITransport(app=server), base_url="http://test"
            ) as client:
                with (
                    pytest.raises(RuntimeError, match="background failed")
                    if fail
                    else nullcontext()
                ):
                    response = await client.post(
                        path, files={"file": ("note.txt", b"hello")}
                    )
                    assert response.status_code == 200
                    assert response.content == b"hello"

    assert events == [
        ("stream", False),
        ("background", False),
        ("stream", False),
        ("background", False),
    ]
    assert len(received) == 2
    assert all(file.file.closed for file in received)
