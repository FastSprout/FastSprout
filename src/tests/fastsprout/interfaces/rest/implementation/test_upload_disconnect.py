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
from fastsprout.interfaces.rest import Rest, rest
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


@pytest.mark.asyncio
@pytest.mark.parametrize("native", [False, True])
async def test_upload_file_is_closed_on_stream_disconnect(native: bool) -> None:
    files: list[UploadFile] = []
    events: list[str] = []

    async def upload(
        file: Annotated[UploadFile, File()],
        resource_value: Annotated[None, Depends(partial(resource, events))],
    ) -> StreamingResponse:
        assert resource_value is None
        files.append(file)

        async def chunks() -> AsyncIterator[bytes]:
            yield await file.read()

        return StreamingResponse(chunks())

    class Public(Facade):
        receive_file = rest.post("/upload")(upload)

    api = Rest()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    if native:
        app.post("/upload")(upload)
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
    assert files[0].file.closed
    assert events == ["disconnect", "close"]
