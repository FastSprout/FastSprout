"""Store the modules explicitly selected by one adapter."""

import sys
from collections.abc import Iterable, Sequence
from typing import overload

from fastsprout.core import FastSproutError

from ..declaration import BoundAction
from ..protocols.console import CommandLineable, Screenable, Stdioable
from ..protocols.helpable import Helpable
from ..protocols.messaging import Consumerable, Subscriptionable
from ..protocols.moduleable import SelectedModule

__all__ = [
    "Console",
    "Messaging",
    "ModuleSelection",
    "TerminalSelection",
    "check_terminal",
]


class ModuleSelection:
    """Optional module-selection implementation for structural adapters."""

    def __init__(self) -> None:
        self.selected: tuple[SelectedModule, ...] = ()

    @property
    def modules(self) -> Sequence[SelectedModule]:
        return self.selected

    def include(self, *modules: SelectedModule) -> None:
        self.selected += modules


class Messaging(ModuleSelection):
    """Create fresh broker connections and subscriptions for each Boot run."""

    def __init__(self, events: Consumerable) -> None:
        super().__init__()
        self.events = events

    def select_interfaces(self) -> tuple[Subscriptionable]:
        session = self.events.session()
        session.include(*self.modules)
        return (session,)


class TerminalSelection(ModuleSelection):
    """Select modules for one interactive process."""

    uses_terminal: bool = True

    def __help__(self) -> str:
        """Read the selected public contracts without starting Boot."""
        return "\n\n".join(
            module.__help__()
            for module in self.modules
            if isinstance(module, Helpable)
        )


class Stdio(TerminalSelection):
    def __init__(self, interface: Stdioable) -> None:
        super().__init__()
        self.include(*interface.modules)
        self.interface = interface

    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        await self.interface.run_stdio(actions)


class Console:
    """Select CLI or TUI, or give one protocol exclusive access to stdio."""

    uses_terminal: bool = True

    @overload
    def __init__(self, cli: CommandLineable, tui: Screenable) -> None: ...

    @overload
    def __init__(self, cli: Stdioable, /) -> None: ...

    def __init__(
        self, cli: CommandLineable | Stdioable, tui: Screenable | None = None
    ) -> None:
        if tui is not None and isinstance(cli, Stdioable):
            raise FastSproutError(
                "A stdio interface requires exclusive access to Console"
            )
        self.cli = cli
        self.tui = tui

    def include(self, *modules: SelectedModule) -> None:
        self.cli.include(*modules)
        if self.tui is not None:
            self.tui.include(*modules)

    @property
    def modules(self) -> Sequence[SelectedModule]:
        return self.cli.modules

    def select_interfaces(self) -> tuple[CommandLineable | Screenable | Stdio]:
        if isinstance(self.cli, Stdioable):
            return (Stdio(self.cli),)
        if self.tui is None:
            raise FastSproutError("Console requires both CLI and TUI")
        if self.cli.modules != self.tui.modules:
            raise FastSproutError(
                "Use Console.include() to share modules between CLI and TUI"
            )
        if (
            not self.cli.command_args
            and sys.stdin
            and sys.stdin.isatty()
            and sys.stdout
            and sys.stdout.isatty()
        ):
            return (self.tui,)
        return (self.cli,)


def check_terminal(adapters: Sequence[object]) -> None:
    if (
        sum(
            getattr(adapter, "uses_terminal", False) is True
            for adapter in adapters
        )
        > 1
    ):
        raise FastSproutError("Select only one terminal interface per Boot")
