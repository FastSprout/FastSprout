from collections.abc import Awaitable, Callable
from typing import Annotated, cast

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
)
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.configuration import (
    success_status,
)
from fastsprout.interfaces.rest.implementation.handler_docs import (
    handler_errors,
    response_default_status,
)
from fastsprout.modular import Facade, Module


class MissingError(Exception):
    pass


@pytest.mark.asyncio
async def test_custom_request_validation_status_is_documented_for_dependencies() -> (
    None
):
    async def quantity(count: int) -> int:
        return count

    async def item(count: Annotated[int, Depends(quantity)]) -> int:
        return count

    async def invalid_request(
        request: Request, error: Exception
    ) -> JSONResponse:
        assert isinstance(error, RequestValidationError)
        return JSONResponse({"errors": error.errors()}, status_code=400)

    @rest.get("/health")
    async def exposed_health() -> bool:
        return True

    class Public(Facade):
        read = rest.get("/item")(item)

        health: Callable[..., Awaitable[bool]] = exposed_health

    native = FastAPI()
    native.get("/item")(item)
    native.add_exception_handler(RequestValidationError, invalid_request)
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.add_exception_handler(RequestValidationError, invalid_request)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        actual = await client.get("/api/public/v0/item?count=wrong")
        expected = await reference.get("/item?count=wrong")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert actual.status_code == expected.status_code == 400
    assert actual.json() == expected.json()
    assert {"400", "422"} <= schema["paths"]["/item"]["get"]["responses"].keys()
    assert "400" not in schema["paths"]["/health"]["get"]["responses"]


@pytest.mark.asyncio
async def test_response_validation_handler_matches_native_and_is_documented() -> (
    None
):
    async def invalid() -> int:
        return cast(int, "not an integer")

    async def invalid_response(
        request: Request, error: Exception
    ) -> JSONResponse:
        assert isinstance(error, ResponseValidationError)
        return JSONResponse(
            {"body": error.body, "errors": error.errors()}, status_code=502
        )

    @rest.get("/raw")
    async def exposed_raw() -> Response:
        return PlainTextResponse("raw")

    class Public(Facade):
        broken = rest.get("/broken")(invalid)

        raw: Callable[..., Awaitable[Response]] = exposed_raw

    native = FastAPI()
    native.get("/broken")(invalid)
    native.add_exception_handler(ResponseValidationError, invalid_response)
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def startup() -> None:
        app.add_exception_handler(ResponseValidationError, invalid_response)

    app.router.add_event_handler("startup", startup)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        actual = await client.get("/api/public/v0/broken")
        expected = await reference.get("/broken")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert actual.status_code == expected.status_code == 502
    assert actual.json() == expected.json()
    assert "502" in schema["paths"]["/broken"]["get"]["responses"]
    assert "502" not in schema["paths"]["/raw"]["get"]["responses"]


@pytest.mark.asyncio
async def test_falsey_response_class_matches_native_fastapi() -> None:
    class FalseMeta(type):
        def __bool__(cls) -> bool:
            return False

    class TextResponse(PlainTextResponse, metaclass=FalseMeta):
        pass

    async def item() -> str:
        return "ok"

    class Public(Facade):
        read = rest.get("/item", response_class=TextResponse)(item)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    native.get("/item", response_class=TextResponse)(item)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        actual = await client.get("/api/public/v0/item")
        expected = await reference.get("/item")

    assert actual.text == expected.text == "ok"
    assert actual.headers["content-type"] == expected.headers["content-type"]


def test_default_status_does_not_invoke_response_metaclass() -> None:
    class CustomMeta(type):
        def __getattribute__(cls, name: str) -> object:
            if name == "__init__":
                raise AssertionError("response metaclass executed")
            return super().__getattribute__(name)

    class CustomResponse(JSONResponse, metaclass=CustomMeta):
        def __init__(self, content: object, status_code: int = 202) -> None:
            super().__init__(content, status_code=status_code)

    assert response_default_status(CustomResponse) == 202


def test_success_status_uses_falsey_response_class() -> None:
    class FalseMeta(type):
        def __bool__(cls) -> bool:
            return False

    class CustomResponse(JSONResponse, metaclass=FalseMeta):
        def __init__(self, content: object, status_code: int = 202) -> None:
            super().__init__(content, status_code=status_code)

    assert success_status(None, CustomResponse, FastAPI()) == 202


def test_default_status_accepts_static_and_class_initializers() -> None:
    class StaticResponse(JSONResponse):
        @staticmethod
        def __init__(status_code: int = 202) -> None:
            pass

    class ClassResponse(JSONResponse):
        @classmethod
        def __init__(cls, status_code: int = 203) -> None:
            pass

    assert response_default_status(StaticResponse) == 202
    assert response_default_status(ClassResponse) == 203


async def action() -> None:
    raise MissingError()


@pytest.mark.parametrize(
    "response", [Response, JSONResponse, PlainTextResponse, HTMLResponse]
)
def test_finds_positional_status_in_native_handler_response(
    response: type[Response],
) -> None:
    async def handler(request: Request, error: Exception) -> Response:
        return response("missing", 404)

    app = FastAPI()
    app.add_exception_handler(MissingError, handler)
    assert handler_errors(action, app) == {404}


def test_finds_keyword_status_from_literal_expansion() -> None:
    async def handler(request: Request, error: Exception) -> Response:
        return PlainTextResponse("missing", **{"status_code": 404})

    app = FastAPI()
    app.add_exception_handler(MissingError, handler)
    assert handler_errors(action, app) == {404}


def test_does_not_guess_status_from_dynamic_arguments() -> None:
    async def handler(request: Request, error: Exception) -> Response:
        return PlainTextResponse("missing", **request.state.options)

    app = FastAPI()
    app.add_exception_handler(MissingError, handler)
    assert handler_errors(action, app) == set()


def test_does_not_guess_status_from_dynamic_positional_arguments() -> None:
    async def handler(request: Request, error: Exception) -> Response:
        return PlainTextResponse(*request.state.args)

    app = FastAPI()
    app.add_exception_handler(MissingError, handler)
    assert handler_errors(action, app) == set()


def test_does_not_guess_status_after_dynamic_positional_arguments() -> None:
    async def handler(request: Request, error: Exception) -> Response:
        return PlainTextResponse("missing", *request.state.args, 404)

    app = FastAPI()
    app.add_exception_handler(MissingError, handler)
    assert handler_errors(action, app) == set()


def test_finds_status_before_dynamic_positional_arguments() -> None:
    async def handler(request: Request, error: Exception) -> Response:
        return PlainTextResponse("missing", 404, *request.state.args)

    app = FastAPI()
    app.add_exception_handler(MissingError, handler)
    assert handler_errors(action, app) == {404}


def test_does_not_guess_status_after_nested_dynamic_arguments() -> None:
    async def handler(request: Request, error: Exception) -> Response:
        return PlainTextResponse(*("missing", *request.state.args, 404))

    app = FastAPI()
    app.add_exception_handler(MissingError, handler)
    assert handler_errors(action, app) == set()


def test_does_not_assume_default_for_custom_response() -> None:
    class CustomResponse(Response):
        pass

    async def handler(request: Request, error: Exception) -> Response:
        return CustomResponse("missing")

    app = FastAPI()
    app.add_exception_handler(MissingError, handler)
    assert handler_errors(action, app) == set()
