from collections.abc import AsyncIterator, Awaitable, Callable
from inspect import signature
from typing import Annotated

import pytest
from fastapi import Body, FastAPI, Form
from fastapi.routing import APIRouter
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
@pytest.mark.skipif(
    "max_body_size" in signature(APIRouter.add_api_route).parameters,
    reason="FastAPI supports route body limits",
)
async def test_unsupported_route_limit_reports_framework_error() -> None:
    @rest.post("/submit", max_body_size=8)
    async def exposed_submit() -> None:
        pass

    class Public(Facade):
        submit: Callable[..., Awaitable[None]] = exposed_submit

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    with pytest.raises(FastSproutError, match="max_body_size"):
        async with app.router.lifespan_context(app):
            pass


@pytest.mark.asyncio
@pytest.mark.skipif(
    "max_body_size" not in signature(APIRouter.add_api_route).parameters,
    reason="FastAPI route body limits",
)
async def test_route_body_limit_matches_fastapi() -> None:
    async def accept(payload: Annotated[str, Body()]) -> str:
        return payload

    class Public(Facade):
        submit = rest.post("/submit", max_body_size=8)(accept)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    native.post("/submit", max_body_size=8)(accept)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        response = await client.post("/api/public/v0/submit", json="too large")
        expected = await reference.post("/submit", json="too large")
    assert response.status_code == expected.status_code == 413
    assert response.text == expected.text


@pytest.mark.asyncio
@pytest.mark.skipif(
    "max_body_size" not in signature(APIRouter.add_api_route).parameters,
    reason="FastAPI route body limits",
)
@pytest.mark.parametrize(
    ("application_limit", "route_limit", "expected_status"),
    [(8, 32, 200), (32, 8, 413), (32, 0, 413)],
)
async def test_route_body_limit_overrides_application_limit(
    application_limit: int, route_limit: int, expected_status: int
) -> None:
    async def accept(payload: Annotated[str, Body()]) -> str:
        return payload

    class Public(Facade):
        submit = rest.post("/submit", max_body_size=route_limit)(accept)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(
        Boot(api),
        factory=lambda application: application(
            max_body_size=application_limit
        ),
    )
    native = FastAPI(max_body_size=application_limit)
    native.post("/submit", max_body_size=route_limit)(accept)

    async def content() -> AsyncIterator[bytes]:
        yield b'"longer '
        yield b'than eight"'

    headers = {"content-type": "application/json"}
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        response = await client.post(
            "/api/public/v0/submit", content=content(), headers=headers
        )
        expected = await reference.post(
            "/submit", content=content(), headers=headers
        )
    assert response.status_code == expected.status_code == expected_status
    assert response.json() == expected.json()


@pytest.mark.asyncio
@pytest.mark.skipif(
    "form_limits" not in signature(APIRouter.add_api_route).parameters,
    reason="FastAPI route form limits",
)
async def test_route_form_limits_match_fastapi() -> None:
    async def accept(
        first: Annotated[str, Form()], second: Annotated[str, Form()]
    ) -> dict[str, str]:
        return {"first": first, "second": second}

    class Public(Facade):
        submit = rest.post("/submit", form_limits={"max_fields": 1})(accept)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    native.post("/submit", form_limits={"max_fields": 1})(accept)
    files = [("first", (None, "one")), ("second", (None, "two"))]
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        response = await client.post("/api/public/v0/submit", files=files)
        expected = await reference.post("/submit", files=files)
    assert response.status_code == expected.status_code == 400
    assert response.json() == expected.json()


@pytest.mark.asyncio
@pytest.mark.skipif(
    "form_limits" not in signature(APIRouter.add_api_route).parameters,
    reason="FastAPI route form limits",
)
@pytest.mark.parametrize("with_file", [False, True])
async def test_route_form_limits_override_application_limit(
    with_file: bool,
) -> None:
    async def accept(
        first: Annotated[str, Form()], second: Annotated[str, Form()]
    ) -> dict[str, str]:
        return {"first": first, "second": second}

    class Public(Facade):
        submit = rest.post("/submit", form_limits={"max_fields": 2})(accept)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(
        Boot(api),
        factory=lambda application: application(
            form_limits={"max_fields": 1, "max_files": 0}
        ),
    )
    native = FastAPI(form_limits={"max_fields": 1, "max_files": 0})
    native.post("/submit", form_limits={"max_fields": 2})(accept)
    files: list[tuple[str, tuple[str | None, str]]] = [
        ("first", (None, "one")),
        ("second", (None, "two")),
    ]
    if with_file:
        files.append(("extra", ("file.txt", "contents")))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        response = await client.post("/api/public/v0/submit", files=files)
        expected = await reference.post("/submit", files=files)
    assert (
        response.status_code
        == expected.status_code
        == (400 if with_file else 200)
    )
    assert response.json() == expected.json()
