"""Register native actions with the MCP SDK for HTTP and stdio."""

import re
from collections.abc import Iterable

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import InvalidSignature
from starlette.applications import Starlette

from fastsprout.core import FastSproutError
from fastsprout.interfaces.common import BoundAction, ModuleSelection
from fastsprout.interfaces.common.groups import includes
from fastsprout.interfaces.common.implementation.contract import (
    ActionContract,
    action_contract,
)
from fastsprout.interfaces.common.implementation.invocation import single_result
from fastsprout.interfaces.common.protocols.moduleable import module_key

from .. import mcp

__all__ = ["MCP"]


def register(
    server: FastMCP, name: str, action: BoundAction, contract: ActionContract
) -> None:
    try:
        server.add_tool(
            single_result(action, contract),
            name=name,
            description=contract.description,
        )
    except InvalidSignature as error:
        raise FastSproutError(f"Invalid MCP tool {name}: {error}") from error


class MCP(ModuleSelection):
    """Expose @mcp actions through Network or Console."""

    def __init__(self, *, prefix: str = "/mcp") -> None:
        super().__init__()
        self.prefix = prefix

    def server(self, actions: Iterable[BoundAction]) -> FastMCP:
        server = FastMCP(stateless_http=True, streamable_http_path="/")
        names: set[str] = set()
        selected = {module_key(module) for module in self.modules}
        for action in actions:
            if selected and action.module_key not in selected:
                continue
            if not includes(action, "mcp", mcp):
                continue
            contract = action_contract(action)
            name = ".".join(
                filter(
                    None,
                    (action.module_name.replace("_", "-"), *contract.hierarchy),
                )
            )
            if (
                not re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", name)
                or name in names
            ):
                raise FastSproutError(f"Invalid or duplicate MCP tool: {name}")
            names.add(name)
            register(server, name, action, contract)
        return server

    def build_asgi(self, actions: tuple[BoundAction, ...]) -> Starlette:
        return self.server(actions).streamable_http_app()

    async def run_stdio(self, actions: Iterable[BoundAction], /) -> None:
        await self.server(actions).run_stdio_async()
