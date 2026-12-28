"""Declare a terminal interface without importing its UI toolkit."""

from fastsprout.core import FastSproutError

from .decorator import ServiceBinding

__all__ = ["CLIUsageError", "TerminalBinding", "cli_binding"]


class TerminalBinding(ServiceBinding):
    """Expose a service or a schema action in a terminal."""


cli_binding: TerminalBinding = TerminalBinding()


class CLIUsageError(FastSproutError):
    """Invalid terminal input."""
