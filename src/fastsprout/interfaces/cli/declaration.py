"""Mark native actions for command discovery."""

from contextvars import ContextVar

from ..common.terminal import CLIUsageError, TerminalBinding, cli_binding

__all__ = ["CLIUsageError", "arguments", "cli", "command"]

cli: TerminalBinding = cli_binding
command: TerminalBinding = cli
arguments: ContextVar[tuple[str, ...]] = ContextVar("cli_arguments")
