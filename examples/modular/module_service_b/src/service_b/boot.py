"""Run this package independently with its own console."""

from fastsprout.boot import Boot
from fastsprout.interfaces.cli import CLI
from fastsprout.interfaces.common import Console
from fastsprout.interfaces.tui import TUI

from .module import module

__all__ = ["boot"]

boot: Boot = Boot(Console(CLI(), TUI()), modules=(module,))
