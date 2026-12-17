import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from starlette.types import ExceptionHandler

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.handler_docs import (
    handler_errors,
)
from fastsprout.modular import Facade, Module

from .delegated_handler_cases import (
    build_response_with_mutation,
    conditional_response,
    conditional_response_with_mutation,
    copy_or_fallback,
    copy_status,
    copy_status_positionally,
    forward,
    forward_assigned,
    forward_or_fallback,
    forward_with_keywords,
    forward_with_mixed_arguments,
    handle_positional_arguments,
    keep_unmapped_status,
    lookup_with_mutating_default,
    replace,
    replace_then_copy,
    status_from_request,
    sync_fallback,
    translate_assigned_status,
    translate_conditional_status,
    translate_status,
    translate_status_by_name,
    translate_status_with_dynamic_key,
    translate_status_with_dynamic_mapping,
    translate_status_with_get,
    unavailable,
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("handler", "status"),
    [
        (forward, 503),
        (forward_assigned, 503),
        (forward_with_keywords, 503),
        (forward_with_mixed_arguments, 503),
        (forward_or_fallback, 429),
        (forward_or_fallback, 503),
        (copy_status, 503),
        (translate_status, 429),
        (translate_assigned_status, 429),
        (translate_conditional_status, 429),
        (translate_status_by_name, 429),
        (translate_status_with_get, 429),
        (keep_unmapped_status, 503),
        (handle_positional_arguments, 429),
        (copy_status_positionally, 503),
        (sync_fallback, 429),
        (copy_or_fallback, 429),
        (copy_or_fallback, 503),
        (conditional_response, 429),
        (conditional_response, 503),
    ],
)
async def test_native_http_handler_matches_documented_status(
    handler: ExceptionHandler, status: int
) -> None:
    # given
    class Public(Facade):
        readiness = rest.get("/ready")(unavailable)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.add_exception_handler(HTTPException, handler)

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        query = "?include-status=true" if status == 503 else ""
        response = await client.get(f"/api/public/v0/ready{query}")

    # then
    assert response.status_code == status
    assert str(status) in schema["paths"]["/ready"]["get"]["responses"]
    if handler in (
        translate_status,
        translate_assigned_status,
        translate_conditional_status,
        translate_status_by_name,
    ):
        assert (
            not {"410", "502", "503"}
            & schema["paths"]["/ready"]["get"]["responses"].keys()
        )


@pytest.mark.parametrize(
    "handler",
    [
        replace,
        replace_then_copy,
        build_response_with_mutation,
        lookup_with_mutating_default,
    ],
)
def test_forwarding_after_mutation_does_not_document_original_status(
    handler: ExceptionHandler,
) -> None:
    # given
    app = FastAPI()
    app.add_exception_handler(HTTPException, handler)

    # when
    statuses = handler_errors(unavailable, app)

    # then
    assert not statuses


def test_conditional_handler_does_not_infer_status_after_condition_calls() -> (
    None
):
    app = FastAPI()
    app.add_exception_handler(HTTPException, conditional_response_with_mutation)
    assert handler_errors(unavailable, app) == {429}


@pytest.mark.parametrize(
    "handler",
    [
        translate_status_with_dynamic_key,
        status_from_request,
        translate_status_with_dynamic_mapping,
    ],
)
def test_handler_does_not_document_a_dynamic_status_mapping(
    handler: ExceptionHandler,
) -> None:
    app = FastAPI()
    app.add_exception_handler(HTTPException, handler)
    assert handler_errors(unavailable, app) == set()
