from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from fastapi import FastAPI, Request

from fastsprout.testing.interfaces import TestRest


@pytest.mark.asyncio
async def test_rest_context_shuts_down_after_a_test_fails() -> None:
    # given
    active = False

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        nonlocal active
        active = True
        try:
            yield
        finally:
            active = False

    app = FastAPI(lifespan=lifespan)

    @app.get("/status")
    async def status() -> bool:
        return active

    # when
    with pytest.raises(RuntimeError, match="test failed") as error:
        async with TestRest(app) as client:
            response = await client.get("/status")
            assert response.status_code == 200 and response.json() is True
            raise RuntimeError("test failed")

    # then
    assert not active and error.type is RuntimeError


@pytest.mark.asyncio
async def test_rest_passes_lifespan_state_to_each_request() -> None:
    # given
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[dict[str, str]]:
        yield {"message": "ready"}

    app = FastAPI(lifespan=lifespan)

    @app.get("/state")
    async def state(request: Request) -> str:
        value: str = request.state.message
        request.state.message = "changed"
        return value

    # when
    async with TestRest(app) as client:
        first = await client.get("/state")
        second = await client.get("/state")

    # then
    assert first.json() == second.json() == "ready"
