"""Run a Textual session inside the selected Boot lifecycle."""

from collections.abc import Iterable

from fastsprout.core import FastSproutError

from ...common import BoundAction
from ...common.implementation.help import HelpText
from ...common.implementation.selection import TerminalSelection
from ...common.implementation.views import ViewActions
from .app import TUIApp
from .view import View

__all__ = ["TUI"]


class TUI(TerminalSelection):
    __doc__ = HelpText("Run an interactive terminal for the selected modules.")

    def __init__(
        self,
        view: type[View] | None = None,
        *,
        vim: bool = False,
        app: type[TUIApp] = TUIApp,
    ) -> None:
        super().__init__()
        if view is not None and not issubclass(view, View):
            raise FastSproutError("TUI expects a View as its application root")
        self.view: type[View] | None = view
        self.vim: bool = vim
        self.app: type[TUIApp] = app

    def build(self, actions: Iterable[BoundAction]) -> TUIApp:
        if self.view is None:
            return self.app(actions)
        if not isinstance(actions, ViewActions):
            raise FastSproutError("A TUI view requires active Boot modules")
        return self.app(actions, view=self.view(), vim=self.vim)

    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        await self.build(actions).run_async()
