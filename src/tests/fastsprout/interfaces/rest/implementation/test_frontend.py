from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import pytest
from fastapi import APIRouter, FastAPI, Header, HTTPException
from fastapi import Depends as FastAPIDepends
from fastapi.testclient import TestClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@rest.get("/ui/health")
async def health() -> str:
    return "api"


class Public(Facade):
    health: Callable[[], Awaitable[str]] = health


async def check_token(token: Annotated[str, Header()]) -> None:
    if token != "allowed":
        raise HTTPException(401)


def frontend(directory: Path) -> APIRouter:
    router = APIRouter(dependencies=[FastAPIDepends(check_token)])
    router.frontend("/", directory=directory, fallback="index.html")
    return router


@pytest.mark.skipif(
    not hasattr(APIRouter, "frontend"),
    reason="FastAPI does not expose frontend()",
)
@pytest.mark.parametrize(
    ("method", "path", "accept", "token", "status", "text"),
    [
        ("GET", "health", "text/html", "denied", 200, '"api"'),
        ("GET", "app.js", "*/*", "allowed", 200, "asset"),
        ("HEAD", "app.js", "*/*", "allowed", 200, ""),
        ("GET", "app.js", "*/*", "denied", 401, '{"detail":"Unauthorized"}'),
        ("GET", "dashboard", "text/html", "allowed", 200, "<h1>frontend</h1>"),
        (
            "GET",
            "dashboard",
            "application/json",
            "allowed",
            404,
            '{"detail":"Not Found"}',
        ),
        ("GET", "missing.js", "*/*", "allowed", 404, '{"detail":"Not Found"}'),
        ("GET", "missing.js", "text/html", "allowed", None, None),
        (
            "POST",
            "dashboard",
            "text/html",
            "allowed",
            404,
            '{"detail":"Not Found"}',
        ),
    ],
)
def test_included_frontend_keeps_native_priority_and_dependencies(
    tmp_path: Path,
    method: str,
    path: str,
    accept: str,
    token: str,
    status: int | None,
    text: str | None,
) -> None:
    # given
    for name, content in (
        ("index.html", "<h1>frontend</h1>"),
        ("app.js", "asset"),
        ("health", "frontend must not shadow the API"),
    ):
        (tmp_path / name).write_text(content, encoding="utf-8")

    @asynccontextmanager
    async def configure(app: FastAPI) -> AsyncIterator[None]:
        mount = next(route for route in app.routes if isinstance(route, Mount))
        version = mount.app
        assert isinstance(version, FastAPI)
        version.include_router(frontend(tmp_path), prefix="/ui")
        yield

    native = FastAPI()
    native.get("/ui/health")(Public().health)
    native.include_router(frontend(tmp_path), prefix="/ui")
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api), factory=lambda app: app(lifespan=configure))
    headers = {"Accept": accept, "Token": token}

    # when
    with TestClient(app) as client, TestClient(native) as reference:
        version = client.request(
            method, f"/api/public/v0/ui/{path}", headers=headers
        )
        original = reference.request(method, f"/ui/{path}", headers=headers)

    # then
    assert (version.status_code, version.text) == (
        original.status_code,
        original.text,
    )
    if status is not None:
        assert (version.status_code, version.text) == (status, text)
