from collections.abc import Awaitable, Callable
from threading import get_ident

import pytest
from fastapi import FastAPI, Request

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import JSONResponse, Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class UnavailableError(FastSproutError):
    pass


@rest.get("/stock")
async def unavailable() -> None:
    raise UnavailableError("No stock")


class InventoryFacade(Facade):
    stock: Callable[[], Awaitable[None]] = unavailable


async def test_rest_handler_propagates_an_unmatched_exception() -> None:
    api = Rest()

    @api.exception_handler(UnavailableError)
    async def handle(error: UnavailableError) -> JSONResponse:
        pytest.fail(f"Handler received an unmatched error: {error}")

    error = ValueError("unmatched")
    dispatch = api.error_handlers[UnavailableError]
    with pytest.raises(ValueError) as caught:
        await dispatch(Request({"type": "http"}), error)
    assert caught.value is error


@pytest.mark.asyncio
@pytest.mark.parametrize("boot_run", [True, False])
async def test_rest_exception_handler_runs_and_documents_status(
    boot_run: bool,
) -> None:
    async def serve(app: FastAPI) -> None:
        async with TestRest(app) as client:
            response = await client.get("/api/inventory/v0/stock")
            schema = await client.get("/api/inventory/v0/openapi.json")
            unscoped = await client.get("/api/v0/stock")

        assert unscoped.status_code == 404
        assert response.status_code == 409
        assert response.json() == {"detail": "No stock"}
        assert "409" in schema.json()["paths"]["/stock"]["get"]["responses"]

    api = Rest(serve=serve)
    api.include(Module(InventoryFacade))

    @api.exception_handler(UnavailableError)
    async def handle(error: UnavailableError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    boot = Boot(api)
    if boot_run:
        await boot.run()
    else:
        await serve(api.asgi(boot))


@pytest.mark.parametrize("boot_run", [True, False])
async def test_sync_exception_handler_runs_in_worker_and_documents_status(
    boot_run: bool,
) -> None:
    # given
    caller_thread = get_ident()
    handler_threads: list[int] = []

    async def serve(app: FastAPI) -> None:
        async with TestRest(app) as client:
            response = await client.get("/api/inventory/v0/stock")
            schema = await client.get("/api/inventory/v0/openapi.json")
        assert response.status_code == 409
        assert response.json() == {"detail": "No stock"}
        assert "409" in schema.json()["paths"]["/stock"]["get"]["responses"]

    api = Rest(serve=serve)
    api.include(Module(InventoryFacade))

    @api.exception_handler(UnavailableError)
    def handle(error: UnavailableError) -> JSONResponse:
        handler_threads.append(get_ident())
        return JSONResponse({"detail": str(error)}, status_code=409)

    # when
    boot = Boot(api)
    if boot_run:
        await boot.run()
    else:
        await serve(api.asgi(boot))

    # then
    assert len(handler_threads) == 1
    assert handler_threads[0] != caller_thread
