from http import HTTPStatus

from fastapi import HTTPException, Request, status
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import PlainTextResponse, Response


async def unavailable() -> str:
    raise HTTPException(503)


async def forward(request: Request, error: HTTPException) -> Response:
    """Keep the original FastAPI response."""
    return await http_exception_handler(request, error)


async def forward_assigned(request: Request, error: HTTPException) -> Response:
    response = await http_exception_handler(request, error)
    return response


async def forward_with_keywords(
    request: Request, error: HTTPException
) -> Response:
    return await http_exception_handler(exc=error, request=request)


async def forward_with_mixed_arguments(
    request: Request, error: HTTPException
) -> Response:
    return await http_exception_handler(request, exc=error)


async def forward_or_fallback(
    request: Request, error: HTTPException
) -> Response:
    return (
        await http_exception_handler(request, error)
        if request.query_params
        else Response(status_code=429)
    )


async def replace(request: Request, error: HTTPException) -> Response:
    error.status_code = 429
    return await http_exception_handler(request, error)


def sync_fallback(request: Request, error: HTTPException) -> Response:
    return PlainTextResponse(error.detail, status_code=429)


def copy_status(request: Request, error: HTTPException) -> Response:
    return PlainTextResponse("Unavailable", status_code=error.status_code)


def translate_status(request: Request, error: HTTPException) -> Response:
    return PlainTextResponse(
        error.detail, status_code={404: 410, 503: 429}[error.status_code]
    )


def translate_assigned_status(
    request: Request, error: HTTPException
) -> Response:
    response = PlainTextResponse(
        error.detail,
        status_code={503: 429}.get(error.status_code, error.status_code),
    )
    return response


def translate_conditional_status(
    request: Request, error: HTTPException
) -> Response:
    return PlainTextResponse(
        error.detail,
        status_code=(
            410
            if HTTPStatus.NOT_FOUND == error.status_code
            else 429
            if error.status_code == HTTPStatus.SERVICE_UNAVAILABLE
            else 502
        ),
    )


def translate_status_by_name(
    request: Request, error: HTTPException
) -> Response:
    return PlainTextResponse(
        error.detail,
        status_code={
            HTTPStatus.NOT_FOUND: HTTPStatus.GONE,
            HTTPStatus.SERVICE_UNAVAILABLE: HTTPStatus.BAD_GATEWAY,
            status.HTTP_503_SERVICE_UNAVAILABLE: status.HTTP_429_TOO_MANY_REQUESTS,
        }[error.status_code],
    )


def handle_positional_arguments(*args: object) -> Response:
    return PlainTextResponse("Slow down", status_code=429)


def translate_status_with_get(
    request: Request, error: HTTPException
) -> Response:
    return PlainTextResponse(
        error.detail,
        status_code={503: 429}.get(error.status_code, error.status_code),
    )


def keep_unmapped_status(request: Request, error: HTTPException) -> Response:
    return PlainTextResponse(
        error.detail,
        status_code={404: 410}.get(error.status_code, error.status_code),
    )


def translate_status_with_dynamic_key(
    request: Request, error: HTTPException
) -> Response:
    return PlainTextResponse(
        error.detail,
        status_code={503: 429, request.state.upstream_status: 410}[
            error.status_code
        ],
    )


def status_from_request(request: Request, error: HTTPException) -> Response:
    return PlainTextResponse(
        error.detail,
        status_code={503: 429}.get(request.state.response_status, 500),
    )


def translate_status_with_dynamic_mapping(
    request: Request, error: HTTPException
) -> Response:
    return PlainTextResponse(
        error.detail,
        status_code={503: 429, **request.state.statuses}.get(
            error.status_code, 500
        ),
    )


async def copy_status_positionally(
    request: Request, error: HTTPException
) -> Response:
    return PlainTextResponse(error.detail, error.status_code)


def copy_or_fallback(request: Request, error: HTTPException) -> Response:
    return PlainTextResponse(
        "Unavailable",
        status_code=error.status_code if request.query_params else 429,
    )


def conditional_response(request: Request, error: HTTPException) -> Response:
    return (
        PlainTextResponse(error.detail, status_code=error.status_code)
        if request.query_params
        else Response(status_code=429)
    )


def replace_then_copy(request: Request, error: HTTPException) -> Response:
    error.status_code = 429
    return PlainTextResponse("Slow down", status_code=error.status_code)


def status_replacing_detail(error: HTTPException) -> str:
    error.status_code = 429
    return "Slow down"


def status_replacing_default(error: HTTPException) -> int:
    error.status_code = 429
    return 429


def lookup_with_mutating_default(
    request: Request, error: HTTPException
) -> Response:
    return PlainTextResponse(
        error.detail,
        status_code={503: 410}.get(
            error.status_code, status_replacing_default(error)
        ),
    )


def build_response_with_mutation(
    request: Request, error: HTTPException
) -> Response:
    return PlainTextResponse(
        status_replacing_detail(error), status_code=error.status_code
    )


def conditional_response_with_mutation(
    request: Request, error: HTTPException
) -> Response:
    return (
        PlainTextResponse(error.detail, status_code=error.status_code)
        if status_replacing_detail(error)
        else Response(status_code=429)
    )
