"""Receive a message over WebSocket and send a reply."""

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, WebSocket, WebSocketException, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestClient


@rest.websocket("/chat")
async def chat(websocket: WebSocket) -> None:
    await websocket.accept()
    message = await websocket.receive_text()
    if not message:
        raise WebSocketException(code=1008, reason="Message cannot be empty")
    await websocket.send_text(f"Hello, {message}!")
    await websocket.close()


def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect("/api/01-websocket/v0/chat") as websocket:
            websocket.send_text("FastSprout")
            message = websocket.receive_text()
            assert message == "Hello, FastSprout!"
            print(message)


if __name__ == "__main__":
    main()
