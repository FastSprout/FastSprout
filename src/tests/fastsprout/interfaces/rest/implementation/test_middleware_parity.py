from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.testclient import TestClient
from starlette.middleware import Middleware
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import JSONResponse

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

ORIGIN = "https://client.example.test"
HEADERS = {
    "access-control-allow-origin",
    "access-control-allow-methods",
    "content-encoding",
    "vary",
}


async def payload(request: Request, response: Response) -> str:
    response.headers["x-endpoint-root-path"] = request.scope["root_path"]
    return "a" * 100


async def missing() -> None:
    raise HTTPException(404, "missing")


async def failure() -> None:
    raise RuntimeError("failed")


async def handle_failure(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse(
        {"error": str(error), "root_path": request.scope["root_path"]},
        status_code=503,
    )


async def record_parent_path(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    before = request.scope["root_path"]
    response = await call_next(request)
    response.headers["x-middleware-root-path"] = (
        f"{before}|{request.scope['root_path']}"
    )
    return response


@rest.get("/payload")
async def exposed_payload(request: Request, response: Response) -> str:
    return await payload(request, response)


@rest.get("/missing")
async def exposed_missing() -> None:
    await missing()


@rest.get("/failure")
async def exposed_failure() -> None:
    await failure()


class Public(Facade):
    payload: Callable[..., Awaitable[str]] = exposed_payload

    missing: Callable[..., Awaitable[None]] = exposed_missing

    failure: Callable[..., Awaitable[None]] = exposed_failure


def middleware() -> list[Middleware]:
    return [
        Middleware(
            CORSMiddleware, allow_origins=[ORIGIN], allow_methods=["GET"]
        ),
        Middleware(GZipMiddleware, minimum_size=32),
    ]


@pytest.mark.parametrize(
    ("method", "path", "status", "allow_origin", "encoding"),
    [
        ("OPTIONS", "/payload", 200, ORIGIN, None),
        ("GET", "/payload", 200, ORIGIN, "gzip"),
        ("GET", "/missing", 404, ORIGIN, None),
        ("GET", "/failure", 503, None, None),
    ],
)
def test_parent_cors_and_gzip_match_native_fastapi(
    method: str,
    path: str,
    status: int,
    allow_origin: str | None,
    encoding: str | None,
) -> None:
    # given
    native = FastAPI(middleware=middleware())
    native.get("/payload")(payload)
    native.get("/missing")(missing)
    native.get("/failure")(failure)
    native.add_exception_handler(Exception, handle_failure)
    native.middleware("http")(record_parent_path)
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api), factory=lambda app: app(middleware=middleware()))
    app.add_exception_handler(Exception, handle_failure)
    app.middleware("http")(record_parent_path)
    headers = {
        "Origin": ORIGIN,
        "Accept-Encoding": "gzip",
        "Access-Control-Request-Method": "GET",
    }

    # when
    with (
        TestClient(
            native, root_path="/proxy", raise_server_exceptions=False
        ) as reference,
        TestClient(
            app, root_path="/proxy", raise_server_exceptions=False
        ) as client,
    ):
        expected = reference.request(method, f"/proxy{path}", headers=headers)
        actual = client.request(
            method, f"/proxy/api/public/v0{path}", headers=headers
        )

    # then
    assert actual.status_code == expected.status_code == status
    assert actual.content == expected.content
    assert actual.headers.get("access-control-allow-origin") == allow_origin
    assert actual.headers.get("content-encoding") == encoding
    assert actual.headers.get("x-middleware-root-path") == expected.headers.get(
        "x-middleware-root-path"
    )
    if path == "/payload" and method == "GET":
        assert expected.headers["x-endpoint-root-path"] == "/proxy"
        assert actual.headers["x-endpoint-root-path"] == "/proxy/api/public/v0"
    assert {name: actual.headers.get(name) for name in HEADERS} == {
        name: expected.headers.get(name) for name in HEADERS
    }
