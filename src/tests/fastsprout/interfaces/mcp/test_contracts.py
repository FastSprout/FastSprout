"""Reject signatures that cannot be invoked from public tool arguments."""

from collections.abc import AsyncIterator
from unittest.mock import patch

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import InvalidSignature

import fastsprout.interfaces.mcp as tools
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.common import BoundAction
from fastsprout.interfaces.mcp import MCP, mcp


class RequestSchema(BaseSchema):
    value: int


async def stream() -> AsyncIterator[RequestSchema]:
    yield RequestSchema(value=1)


def test_sdk_signature_error_names_the_tool() -> None:
    async def price(request: RequestSchema) -> RequestSchema:
        return request

    action = BoundAction(price, "price", (), (mcp,))
    with (
        patch.object(
            FastMCP, "add_tool", side_effect=InvalidSignature("invalid input")
        ),
        pytest.raises(
            FastSproutError, match="Invalid MCP tool price: invalid input"
        ),
    ):
        MCP().build_asgi((action,))


async def variable(*items: RequestSchema) -> RequestSchema:
    return items[0]


async def hidden(
    dependency: RequestSchema = Depends(),
    request: RequestSchema | None = None,
    /,
) -> RequestSchema:
    return request or dependency


@pytest.mark.parametrize(
    ("action", "message"),
    [
        (BoundAction(stream, "stream", (), (mcp,)), "single result"),
        (BoundAction(variable, "variable", (), (mcp,)), "variadic"),
        (BoundAction(hidden, "hidden", (), (mcp,)), "positional dependency"),
    ],
)
def test_invalid_tool(action: BoundAction, message: str) -> None:
    with pytest.raises(FastSproutError, match=message):
        MCP().build_asgi((action,))


def test_missing_export() -> None:
    assert not hasattr(tools, "unregistered")
