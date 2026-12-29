"""Send action results without exposing file paths as JSON."""

from collections.abc import Awaitable, Callable
from functools import wraps
from inspect import signature

from starlette.responses import FileResponse, StreamingResponse

from fastsprout.core import FastSproutError, Path
from fastsprout.core.depends.fields import defer_field_owner
from fastsprout.interfaces.common.implementation.contract import (
    publish_signature,
)

from .input_types import resolve_input_type
from .stream import retain_body

__all__ = ["attachment", "attachment_schema", "response_endpoint"]


def attachment_schema() -> dict[str, object]:
    return {
        "content": {
            "application/octet-stream": {
                "schema": {"type": "string", "format": "binary"}
            }
        }
    }


def attachment(result: object, status_code: int | None) -> FileResponse:
    if not isinstance(result, Path):
        raise FastSproutError(f"Expected Path, got {type(result).__name__}")
    return FileResponse(
        result, filename=result.name, status_code=status_code or 200
    )


def response_endpoint(
    call: Callable[..., Awaitable[object]],
    native: Callable[..., object],
    status_code: int | None,
) -> Callable[..., Awaitable[object]]:
    exposed = signature(call)
    download = resolve_input_type(exposed.return_annotation) is Path
    if download:
        exposed = exposed.replace(return_annotation=FileResponse)

    @wraps(call)
    async def dispatch(**values: object) -> object:
        with defer_field_owner(native):
            result = await call(**values)
        if download:
            return attachment(result, status_code)
        if isinstance(result, StreamingResponse):
            retain_body(result)
        return result

    publish_signature(dispatch, exposed)
    return dispatch
