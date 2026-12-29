from collections.abc import AsyncIterator
from functools import partial
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, File, UploadFile
from httpx import ASGITransport, AsyncClient
from starlette.requests import ClientDisconnect
from starlette.responses import StreamingResponse
from starlette.types import Message, Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.core import Path
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Facade, Module


async def disconnect(send: Send, message: Message) -> None:
    if message["type"] == "http.response.body" and message.get("more_body"):
        raise OSError("client disconnected")
    await send(message)


async def resource(events: list[str]) -> AsyncIterator[None]:
    try:
        yield
    except ClientDisconnect:
        events.append("disconnect")
        raise
    finally:
        events.append("close")


async def chunks(file: UploadFile | Path) -> AsyncIterator[bytes]:
    yield file.read_bytes() if isinstance(file, Path) else await file.read()


@pytest.mark.asyncio
@pytest.mark.parametrize("native", [False, True])
async def test_upload_file_is_closed_on_stream_disconnect(native: bool) -> None:
    files: list[UploadFile | Path] = []
    events: list[str] = []

    dependency = Depends(partial(resource, events))

    async def native_upload(
        file: Annotated[UploadFile, File()],
        resource_value: Annotated[None, dependency],
    ) -> StreamingResponse:
        assert resource_value is None
        files.append(file)
        return StreamingResponse(chunks(file))

    @rest.post("/upload")
    async def path_upload(
        file: Path, resource_value: Annotated[None, dependency]
    ) -> StreamingResponse:
        assert resource_value is None
        files.append(file)
        return StreamingResponse(chunks(file))

    class Public(Facade):
        receive_file = path_upload

    api = REST()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    if native:
        app.post("/upload")(native_upload)
    path = "/upload" if native else "/api/public/v0/upload"

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
        await app(scope, receive, partial(disconnect, send))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(ClientDisconnect):
            await client.post(path, files={"file": ("note.txt", b"hello")})

    assert len(files) == 1
    assert (
        not files[0].exists()
        if isinstance(files[0], Path)
        else files[0].file.closed
    )
    assert events == ["disconnect", "close"]
