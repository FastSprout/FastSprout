from collections.abc import AsyncIterator
from contextlib import nullcontext
from typing import Annotated

import pytest
from fastapi import BackgroundTasks, FastAPI, File, UploadFile
from fastapi.responses import StreamingResponse
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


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
