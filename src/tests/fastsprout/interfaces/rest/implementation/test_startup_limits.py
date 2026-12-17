from typing import Annotated

import pytest
from fastapi import Body, FastAPI, Form
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


def set_limit_on_startup(app: FastAPI, scope: str) -> None:
    target = app if scope == "application" else app.router
    vars(target)["max_body_size"] = 32

    async def limit() -> None:
        vars(target)["max_body_size"] = 8

    app.router.on_startup.append(limit)


@pytest.mark.asyncio
@pytest.mark.skipif(
    not hasattr(FastAPI(), "max_body_size"), reason="FastAPI body limits"
)
@pytest.mark.parametrize("scope", ["application", "router"])
async def test_startup_body_limit_matches_fastapi(scope: str) -> None:
    async def accept(payload: Annotated[str, Body()]) -> str:
        return payload

    class Public(Facade):
        submit = rest.post("/submit")(accept)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    set_limit_on_startup(app, scope)
    set_limit_on_startup(native, scope)
    native.post("/submit")(accept)

    async with (
        app.router.lifespan_context(app),
        native.router.lifespan_context(native),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        actual = await client.post("/api/public/v0/submit", json="too large")
        expected = await reference.post("/submit", json="too large")

    assert expected.status_code == (413 if scope == "application" else 200)
    assert (actual.status_code, actual.text) == (
        expected.status_code,
        expected.text,
    )


@pytest.mark.asyncio
@pytest.mark.skipif(
    not hasattr(FastAPI().router, "form_limits"), reason="FastAPI form limits"
)
async def test_startup_form_limit_matches_fastapi() -> None:
    # given
    async def accept(
        first: Annotated[str, Form()], second: Annotated[str, Form()]
    ) -> dict[str, str]:
        return {"first": first, "second": second}

    class Public(Facade):
        submit = rest.post("/submit")(accept)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    native.post("/submit")(accept)
    for target in (app, native):

        async def change_limit(application: FastAPI = target) -> None:
            vars(application.router)["form_limits"] = {"max_fields": 1}

        target.router.on_startup.append(change_limit)
    files = [("first", (None, "one")), ("second", (None, "two"))]

    # when
    async with (
        app.router.lifespan_context(app),
        native.router.lifespan_context(native),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        actual = await client.post("/api/public/v0/submit", files=files)
        expected = await reference.post("/submit", files=files)

    # then
    assert expected.status_code == 400
    assert (actual.status_code, actual.text) == (
        expected.status_code,
        expected.text,
    )
