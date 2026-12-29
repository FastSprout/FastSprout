"""Negotiate an MCP session through a real Boot subprocess."""

from pathlib import Path
from sys import executable
from typing import cast

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.cli import CLI
from fastsprout.interfaces.common import Console
from fastsprout.interfaces.common.protocols.console import (
    CommandLineable,
    Stdioable,
)
from fastsprout.interfaces.mcp import MCP
from fastsprout.interfaces.tui import TUI
from fastsprout.modular import Module

from . import warehouse


async def test_stdio_command() -> None:
    params = StdioServerParameters(
        command=str(Path(executable).parent / "fastsprout"),
        args=["boot", "run", "--application", "examples.boot.prices:boot"],
    )
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write) as client,
    ):
        await client.initialize()
        result = await client.call_tool(
            "prices.quote", {"request": {"quantity": 3}}
        )
        assert result.structuredContent == {"total": 36}


async def test_stdio_uses_console_modules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[str] = []

    async def serve(server: FastMCP) -> None:
        seen.extend(tool.name for tool in await server.list_tools())

    monkeypatch.setattr(FastMCP, "run_stdio_async", serve)
    console = Console(MCP())
    console.include(Module.from_namespace(warehouse.__name__))
    await Boot(console).run()
    assert seen == ["warehouse.count"]


def test_exclusive_terminal() -> None:
    with pytest.raises(FastSproutError, match="exclusive"):
        Console(cast(CommandLineable, MCP()), TUI())
    with pytest.raises(FastSproutError, match="both CLI and TUI"):
        Console(cast(Stdioable, CLI())).select_interfaces()
    with pytest.raises(FastSproutError, match="only one terminal"):
        Boot(Console(MCP()), Console(CLI(), TUI()))
