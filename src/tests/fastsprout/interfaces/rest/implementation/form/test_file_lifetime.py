from collections.abc import AsyncIterator
from contextlib import nullcontext
from typing import Annotated

import pytest
from fastapi import BackgroundTasks, FastAPI, UploadFile
from fastapi.responses import StreamingResponse
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import Path
from fastsprout.interfaces.rest import REST, File, rest
from fastsprout.modular import Facade, Module


def closed(file: UploadFile | Path) -> bool:
    return not file.exists() if isinstance(file, Path) else file.file.closed


def finish_upload(
    events: list[tuple[str, bool]], file: UploadFile | Path, fail: bool
) -> None:
    events.append(
        (
            "background",
            closed(file),
        )
    )
    if fail:
        raise RuntimeError("background failed")


async def chunks(
    events: list[tuple[str, bool]], file: UploadFile | Path
) -> AsyncIterator[bytes]:
    events.append(("stream", closed(file)))
    yield file.read_bytes() if isinstance(file, Path) else await file.read()


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [False, True])
async def test_uploaded_file_lifetime_matches_fastapi_for_streaming(
    fail: bool,
) -> None:
    events: list[tuple[str, bool]] = []
    received: list[UploadFile | Path] = []

    def handle_upload(
        background: BackgroundTasks, file: UploadFile | Path
    ) -> StreamingResponse:
        received.append(file)

        background.add_task(finish_upload, events, file, fail)
        return StreamingResponse(chunks(events, file), background=background)

    async def native_upload(
        background: BackgroundTasks, file: Annotated[UploadFile, File()]
    ) -> StreamingResponse:
        return handle_upload(background, file)

    @rest.post("/upload")
    async def path_upload(
        background: BackgroundTasks, file: Path
    ) -> StreamingResponse:
        return handle_upload(background, file)

    class Public(Facade):
        upload = path_upload

    native = FastAPI()
    native.post("/upload")(native_upload)
    api = REST()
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
    assert all(closed(file) for file in received)
