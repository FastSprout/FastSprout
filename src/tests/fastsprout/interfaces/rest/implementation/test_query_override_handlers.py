"""Query errors retain their owning schema when dependencies are rebuilt."""

from collections.abc import Awaitable, Callable
from typing import Annotated, cast

import pytest
from fastapi import (
    Depends,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.exceptions import (
    RequestValidationError,
    ValidationException,
    WebSocketRequestValidationError,
)
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from fastsprout.interfaces.rest import rest
from fastsprout.modular import Facade
from fastsprout.testing.interfaces import TestRest

from .query_override_support import (
    DefaultSchema,
    ResultSchema,
    app_for,
    default,
)


class TestQueryOverrideHandlers:
    def test_websocket_query_errors_with_dependency_overrides(self) -> None:
        # given
        @rest.websocket("/chat")
        async def chat_action(
            websocket: WebSocket,
            value: Annotated[DefaultSchema, Depends(default)],
        ) -> None:
            await websocket.accept()
            await websocket.send_text(str(value.price_limit))
            await websocket.close()

        class Catalog(Facade):
            chat: Callable[..., Awaitable[None]] = chat_action

        app = app_for(Catalog)
        # when
        with TestClient(app) as client:
            with client.websocket_connect(
                "/api/catalog/v0/chat?price-limit=2"
            ) as ws:
                assert ws.receive_text() == "2"
            with pytest.raises(WebSocketDisconnect) as error:
                with client.websocket_connect(
                    "/api/catalog/v0/chat?price-limit=0"
                ):
                    pass

        # then
        reason = cast(list[dict[str, object]], cast(object, error.value.reason))
        assert reason[0]["loc"] == ["query", "price-limit"]

    @pytest.mark.parametrize("synchronous", [False, True])
    async def test_custom_http_handler_receives_public_error_location(
        self, synchronous: bool
    ) -> None:
        # given
        @rest.query
        async def find_items(
            value: Annotated[DefaultSchema, Depends(default)],
        ) -> ResultSchema:
            return ResultSchema(value=value.price_limit)

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = find_items

        app = app_for(Catalog)

        def sync_handle(_: Request, error: Exception) -> JSONResponse:
            assert isinstance(error, RequestValidationError)
            return JSONResponse(
                {"location": error.errors()[0]["loc"]}, status_code=422
            )

        async def async_handle(
            request: Request, error: Exception
        ) -> JSONResponse:
            return sync_handle(request, error)

        app.add_exception_handler(
            RequestValidationError, sync_handle if synchronous else async_handle
        )

        # when
        async with TestRest(app) as client:
            response = await client.get("/api/catalog/v0/find?price-limit=0")

        # then
        assert response.json()["location"] == ["query", "price-limit"]

    @pytest.mark.parametrize("generic", [False, True])
    async def test_removed_validation_handler_preserves_fallback(
        self,
        generic: bool,
    ) -> None:
        # given
        @rest.query
        async def find_items(
            value: Annotated[DefaultSchema, Depends(default)],
        ) -> ResultSchema:
            return ResultSchema(value=value.price_limit)

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = find_items

        app = app_for(Catalog)
        del app.exception_handlers[RequestValidationError]
        if generic:

            @app.exception_handler(ValidationException)
            async def handle(
                _: Request, error: ValidationException
            ) -> JSONResponse:
                return JSONResponse(
                    {"location": error.errors()[0]["loc"]}, status_code=422
                )

        # when
        async with TestRest(app) as client:
            if generic:
                response = await client.get(
                    "/api/catalog/v0/find?price-limit=0"
                )
                # then
                assert response.json()["location"] == ["query", "price-limit"]
            else:
                with pytest.raises(RequestValidationError) as error:
                    await client.get("/api/catalog/v0/find?price-limit=0")
                # then
                assert error.value.errors()[0]["loc"] == (
                    "query",
                    "price-limit",
                )

    @pytest.mark.parametrize("generic", [False, True])
    def test_custom_websocket_handler_receives_public_error_location(
        self,
        generic: bool,
    ) -> None:
        # given
        @rest.websocket("/chat")
        async def chat_action(
            websocket: WebSocket,
            value: Annotated[DefaultSchema, Depends(default)],
        ) -> None:
            await websocket.accept()
            await websocket.send_text(str(value.price_limit))

        class Catalog(Facade):
            chat: Callable[..., Awaitable[None]] = chat_action

        app = app_for(Catalog)
        seen: list[object] = []
        if generic:
            del app.exception_handlers[WebSocketRequestValidationError]

        @app.exception_handler(
            ValidationException if generic else WebSocketRequestValidationError
        )
        async def handle(socket: WebSocket, error: ValidationException) -> None:
            seen.append(error.errors()[0]["loc"])
            await socket.close(code=1008)

        # when
        with TestClient(app) as client, pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/api/catalog/v0/chat?price-limit=0"):
                pass

        # then
        assert seen == [("query", "price-limit")]
