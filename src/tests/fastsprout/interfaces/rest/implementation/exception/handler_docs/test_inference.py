from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

import fastsprout.interfaces.rest.implementation.handler_docs as handler_docs
from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.handler_docs import (
    handler_errors,
)
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_documents_native_handler_without_executing_it() -> None:
    calls: list[str] = []

    class MissingError(Exception):
        pass

    @rest.query
    async def exposed_item() -> str:
        calls.append("action")
        if not True:
            raise HTTPException(410)
        raise MissingError()

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    @app.exception_handler(MissingError)
    async def missing(request: Request, error: Exception) -> JSONResponse:
        calls.append("handler")
        if not True:
            return JSONResponse({}, status_code=409)
        response: JSONResponse = JSONResponse(
            {"detail": "missing"}, status_code=404
        )
        return response

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        assert calls == []
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404
    responses = schema["paths"]["/item"]["get"]["responses"]
    assert "404" in responses
    assert "409" not in responses
    assert "410" not in responses


def test_uses_nearest_handler_and_ignores_caught_exceptions() -> None:

    class ParentError(Exception):
        pass

    class ChildError(ParentError):
        pass

    async def parent_handler(
        request: Request, error: Exception
    ) -> JSONResponse:
        return JSONResponse({}, status_code=409)

    async def child_handler(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=403)

    async def action() -> None:
        try:
            raise ParentError()
        except ParentError:
            pass
        raise ChildError()

    app = FastAPI()
    app.add_exception_handler(ParentError, parent_handler)
    app.add_exception_handler(ChildError, child_handler)
    assert handler_errors(action, app) == {403}


def test_does_not_guess_dynamic_handler_status() -> None:

    class DynamicError(Exception):
        pass

    async def handler(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=request.state.code)

    async def action() -> None:
        raise DynamicError()

    app = FastAPI()
    app.add_exception_handler(DynamicError, handler)
    assert handler_errors(action, app) == set()


def test_does_not_infer_status_after_response_mutation() -> None:
    async def handler(request: Request, error: Exception) -> JSONResponse:
        response = JSONResponse({}, status_code=409)
        response.status_code = 404
        return response

    async def action() -> None:
        raise LookupError()

    app = FastAPI()
    app.add_exception_handler(LookupError, handler)
    assert handler_errors(action, app) == set()


@pytest.mark.asyncio
async def test_documents_exception_from_fastapi_dependency() -> None:
    class DeniedError(Exception):
        pass

    async def authorize() -> None:
        raise DeniedError()

    @rest.query
    async def exposed_item(auth: Annotated[None, Depends(authorize)]) -> str:
        return "ok"

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    @app.exception_handler(DeniedError)
    async def denied(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=403)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 403
    assert "403" in schema["paths"]["/item"]["get"]["responses"]


def test_source_unavailable_is_not_executed_or_guessed() -> None:
    namespace: dict[str, object] = {}
    exec("def handler(request, error): return None", namespace)
    assert handler_docs.handler_statuses(namespace["handler"]) == set()
    assert handler_errors(None, FastAPI()) == set()
    assert handler_docs.return_calls("not valid python !", "handler") == ()
    assert (
        handler_docs.return_calls("def other(): return None", "handler") == ()
    )
