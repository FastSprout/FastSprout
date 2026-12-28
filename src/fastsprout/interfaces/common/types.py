"""Names accepted by shared interface declarations."""

from typing import Literal

__all__ = ["InterfaceGroup", "InterfaceName"]

type InterfaceGroup = Literal["network", "console", "messaging"]
type InterfaceName = Literal[
    "rest", "web", "grpc", "mcp", "cli", "tui", "events"
]
