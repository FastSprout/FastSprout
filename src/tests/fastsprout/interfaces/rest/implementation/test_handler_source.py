import ast

import pytest

import fastsprout.interfaces.rest.implementation.handler_docs as handler_docs
from fastsprout.interfaces.rest.implementation.exception.syntax import (
    safe_return_branches,
)


def test_unparseable_handler_source_does_not_imply_forwarding() -> None:
    assert safe_return_branches("async def handler") == ()


@pytest.mark.parametrize(
    "call",
    [
        "http_exception_handler(**values)",
        "http_exception_handler(req=request, error=error)",
        "http_exception_handler(request, HTTPException(429))",
    ],
)
def test_forwarding_must_bind_the_original_arguments(call: str) -> None:
    expression = ast.parse(call, mode="eval").body
    assert isinstance(expression, ast.Call)
    assert handler_docs.forwarded_arguments(expression) is None
