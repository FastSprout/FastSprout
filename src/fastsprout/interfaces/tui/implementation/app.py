"""Browse actions, validate forms and keep results in a terminal transcript."""

import asyncio
from collections.abc import AsyncIterable, Callable, Iterable
from contextlib import suppress
from functools import partial
from inspect import isawaitable
from typing import ClassVar

from pydantic import BaseModel, ValidationError
from rich.console import RenderableType, RichCast
from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.events import Key
from textual.widgets import Footer, Header, Input, OptionList, RichLog, Static

from fastsprout.core import FastSproutError

from ...common import BoundAction
from ...common.implementation.result import result_view
from ...common.implementation.views import ViewActions
from .commands import Command, discover
from .crud import Records
from .form import RequestForm
from .view import ActionButton, View, layout, shortcuts

__all__ = ["TUIApp"]


class TUIApp(App[None]):
    """Subclass to customize the title, CSS, key bindings or result renderer."""

    TITLE: str | None = "FastSprout"
    ENABLE_COMMAND_PALETTE: ClassVar[bool] = False
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "cancel", "Cancel"),
        Binding("ctrl+l", "clear", "Clear history"),
        Binding("ctrl+q", "quit", "Quit", priority=True),
        Binding("up", "previous", "Previous", show=False),
        Binding("down", "next", "Next", show=False),
    ]
    DEFAULT_CSS: ClassVar[str] = """
    TUIApp Screen { padding: 0 2; }
    #history { height: 1fr; padding: 1 1; }
    #commands { height: auto; max-height: 9; border: none; background: $panel; }
    #prompt { border: tall $panel; margin-bottom: 1; }
    #prompt:focus { border: tall $accent; }
    #status { color: $text-muted; margin: 0 1 1 1; }
    """

    def __init__(
        self,
        actions: Iterable[BoundAction],
        *,
        view: View | None = None,
        vim: bool = False,
    ) -> None:
        super().__init__()
        self.view: View | None = view
        self.vim: bool = vim
        self.active_actions: ViewActions | None = (
            actions if isinstance(actions, ViewActions) else None
        )
        self.custom: dict[str, tuple[Callable[..., object], str]] = (
            shortcuts(view) if view else {}
        )
        self.commands: dict[str, Command] = discover(actions)
        self.keys: dict[str, str] = {}
        self.matches: list[str] = []
        self.pending: asyncio.Task[None] | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        if self.view and self.active_actions is not None:
            paths = {id(c.reference): path for path, c in self.commands.items()}
            with Vertical(id="views"):
                yield from layout(
                    self.view, self.active_actions, paths, self.vim
                )
        yield RichLog(id="history", wrap=True, max_lines=2000)
        yield Static(id="status")
        yield OptionList(id="commands", markup=False)
        yield Input(placeholder="Type / to browse actions", id="prompt")
        yield Footer()

    def on_mount(self) -> None:
        self.history: RichLog = self.query_one("#history", RichLog)
        self.prompt: Input = self.query_one("#prompt", Input)
        self.menu: OptionList = self.query_one("#commands", OptionList)
        self.status: Static = self.query_one("#status", Static)
        self.menu.can_focus = False
        self.menu.display = False
        if self.view:
            self.history.styles.height = 5
            self.configure_views()
            labels = [f"[{key}] {self.custom[key][1]}" for key in self.keys]
            self.status.update(
                Text(
                    "   ".join(
                        [": Commands    ? Actions    Tab Change focus", *labels]
                    )
                )
            )
            return
        self.prompt.focus()
        self.history.write(Text("Available actions", style="bold"))
        for path in self.commands:
            self.history.write(Text(path, style="cyan"))
        self.status.update(
            f"{len(self.commands)} actions   / Browse   Up/Down Select   Enter Open"
        )

    def configure_views(self) -> None:
        visible = {button.path for button in self.query(ActionButton)}
        self.commands = {
            path: c for path, c in self.commands.items() if path in visible
        }
        self.keys = {
            key: path
            for key, (target, _) in self.custom.items()
            for path, c in self.commands.items()
            if target is c.source
        }
        for records in self.query(Records):
            for name in records.operations:
                target = getattr(type(records.service), name, None)
                records.custom.update(
                    {
                        key: (name, label)
                        for key, (action, label) in self.custom.items()
                        if action is target
                    }
                )
            records.hints()
        first = next(iter(self.query("DataTable, ActionButton")), None)
        if first:
            first.focus()

    @on(ActionButton.Pressed)
    def clicked_action(self, event: ActionButton.Pressed) -> None:
        if isinstance(event.button, ActionButton):
            self.submit(self.commands[event.button.path], {}, False)

    def on_key(self, event: Key) -> None:
        if self.prompt.has_focus and self.menu.display and event.key == "tab":
            self.complete_command()
            event.prevent_default()
            event.stop()
            return
        if isinstance(self.focused, Input) or len(self.screen_stack) > 1:
            return
        key = event.character if event.is_printable else event.key
        if key and key in self.keys:
            self.submit(self.commands[self.keys[key]], {}, False)
            event.stop()
        elif event.character == ":":
            self.prompt.focus()
            self.prompt.value = "/"
            event.stop()

    def complete_command(self) -> None:
        command = self.commands[self.matches[self.menu.highlighted or 0]]
        self.prompt.value = command.complete(self.prompt.value)
        self.prompt.action_end()

    @on(Input.Changed, "#prompt")
    def filter_commands(self, event: Input.Changed) -> None:
        if not event.value:
            self.menu.display = False
            return
        query = (
            event.value.partition(" --")[0].strip().removeprefix("/").lower()
        )
        self.matches = [path for path in self.commands if query in path]
        self.menu.clear_options()
        self.menu.add_options(
            Text.assemble(
                (path, "bold cyan"),
                "   ",
                self.commands[path].description.partition("\n")[0],
            )
            for path in self.matches
        )
        self.menu.highlighted = 0
        self.menu.display = bool(self.matches)
        self.status.update(
            "No matching action"
            if not self.matches
            else "Up/Down Select   Enter Open   Esc Back"
        )

    def action_previous(self) -> None:
        self.menu.action_cursor_up()

    def action_next(self) -> None:
        self.menu.action_cursor_down()

    def action_clear(self) -> None:
        self.history.clear()

    def action_cancel(self) -> None:
        if self.pending is not None:
            self.pending.cancel()
        self.prompt.value = ""
        self.status.update("/ Browse actions")

    @on(OptionList.OptionSelected, "#commands")
    def selected_command(self, event: OptionList.OptionSelected) -> None:
        self.select_command(event.option_index)

    @on(Input.Submitted, "#prompt")
    def open_command(self) -> None:
        if self.menu.highlighted is not None and self.menu.display:
            self.select_command(self.menu.highlighted)

    def select_command(self, index: int) -> None:
        if self.pending is not None:
            return
        command = self.commands[self.matches[index]]
        _, separator, options = self.prompt.value.partition(" --")
        if options == "help":
            self.history.write(command.help_text())
            return
        try:
            values = command.parse(options) if separator else {}
        except (ValueError, FastSproutError) as error:
            self.status.update(Text(str(error)))
            return
        self.submit(command, values, bool(separator))

    def submit(
        self, command: Command, values: dict[str, object], inline: bool
    ) -> None:
        self.prompt.value = ""
        if command.model is None:
            self.start(command, None)
            return
        if inline:
            try:
                request = command.model.model_validate(values, by_name=True)
            except ValidationError:
                pass
            else:
                self.start(command, request)
                return
        self.push_screen(
            RequestForm(command.path, command.model, values),
            partial(self.start, command),
        )

    def start(self, command: Command, request: BaseModel | None) -> None:
        if self.pending is not None or (
            command.model is not None and request is None
        ):
            return
        self.prompt.disabled = True
        self.history.write(Text(command.path, style="bold cyan"))
        self.status.update("Running   Esc Cancel")
        self.pending = asyncio.create_task(self.execute(command, request))

    def render_result(self, value: object) -> RenderableType:
        """Return a Rich renderable for one result or stream item."""
        if isinstance(value, RichCast):
            return value.__rich__()
        return result_view(value)

    async def show_result(self, result: object) -> None:
        if isawaitable(result):
            result = await result
        if isinstance(result, AsyncIterable):
            async for item in result:
                self.history.write(self.render_result(item))
        elif result is not None:
            self.history.write(self.render_result(result))

    async def execute(
        self, command: Command, request: BaseModel | None
    ) -> None:
        try:
            await self.show_result(command.call(request))
            self.status.update("Done   / Browse actions")
        except asyncio.CancelledError:
            self.status.update("Cancelled")
            raise
        except Exception as error:
            self.history.write(Text(str(error), style="bold red"))
            self.status.update("Failed   / Browse actions")
        finally:
            self.pending = None
            self.prompt.disabled = False
            self.prompt.focus()

    async def on_unmount(self) -> None:
        if self.pending is not None:
            self.pending.cancel()
            with suppress(asyncio.CancelledError):
                await self.pending
