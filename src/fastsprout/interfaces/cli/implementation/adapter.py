"""Build the Typer command tree from the active modules."""

import sys
from collections.abc import AsyncIterable, Callable, Iterable, Sequence
from inspect import isawaitable
from typing import Annotated, Literal

import typer
from pydantic_core import to_json, to_jsonable_python
from rich.console import Console
from rich.pretty import Pretty
from rich.table import Table
from rich.text import Text
from typer.main import get_command

from fastsprout.core import FastSproutError

from ...common import BoundAction, ModuleSelection
from ...common.implementation.contract import action_contract
from ...common.implementation.help import HelpText
from ...common.protocols.helpable import Helpable
from ..declaration import CliUsageError, arguments, command
from .options import callback

__all__ = ["Cli"]


def options(
    output: Annotated[
        Literal["json", "rich"] | None,
        typer.Option(help="Rich in a terminal, JSON when redirected."),
    ] = None,
) -> None:
    """Typer passes root options to the result callback after command selection."""


def cell(value: object) -> Text | Pretty:
    return Text(value) if isinstance(value, str) else Pretty(value)


def render(value: object, console: Console | None) -> None:
    if console is None:
        typer.echo(to_json(value))
        return
    data = to_jsonable_python(value)
    rows = data if isinstance(data, list) else [data]
    if not rows or not all(isinstance(row, dict) and row for row in rows):
        console.print(Pretty(data))
        return
    columns = dict.fromkeys(key for row in rows for key in row)
    table = Table(header_style="bold cyan")
    for name in columns:
        table.add_column(Text(name.replace("_", " ").title()))
    for row in rows:
        table.add_row(*(cell(row.get(name, "")) for name in columns))
    console.print(table)


async def dispatch(
    invoke: Callable[[], object], output: Literal["json", "rich"] | None
) -> None:
    rich = output == "rich" or (output is None and sys.stdout.isatty())
    console = Console() if rich else None
    result = invoke()
    if isawaitable(result):
        result = await result
    if isinstance(result, AsyncIterable):
        async for item in result:
            render(item, console)
    elif result is not None:
        render(result, console)


def register_groups(
    groups: dict[tuple[str, ...], typer.Typer], path: tuple[str, ...]
) -> None:
    for i in range(1, len(path)):
        if path[:i] not in groups:
            group = typer.Typer()
            groups[path[: i - 1]].add_typer(group, name=path[i - 1])
            groups[path[:i]] = group


def application(actions: Iterable[BoundAction]) -> typer.Typer:
    root = typer.Typer(callback=options, result_callback=dispatch, help="")
    groups: dict[tuple[str, ...], typer.Typer] = {(): root}
    commands: set[tuple[str, ...]] = set()
    for action in actions:
        if command not in (*action.bindings, *action.group_bindings):
            continue
        contract = action_contract(action)
        path = contract.hierarchy
        if path in groups or any(
            path[:i] in commands for i in range(1, len(path) + 1)
        ):
            raise FastSproutError(f"Conflicting CLI command: {' '.join(path)}")
        register_groups(groups, path)
        commands.add(path)
        groups[path[:-1]].command(path[-1], help=contract.description)(
            callback(action, contract.signature)
        )
    return root


class Cli(ModuleSelection):
    __doc__ = HelpText(
        "Run one command on Boot's event loop and print its result."
    )

    def __help__(self) -> str:
        """Read the selected public contracts without starting Boot."""
        return "\n\n".join(
            module.__help__()
            for module in self.modules
            if isinstance(module, Helpable)
        )

    def __init__(
        self, *, args: Sequence[str] | None = None, name: str | None = None
    ) -> None:
        super().__init__()
        self.args = args
        self.name = name

    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        result = self.parse(application(actions))
        if isawaitable(result):
            await result

    def parse(self, app: typer.Typer) -> object:
        args = (
            self.args
            if self.args is not None
            else arguments.get(tuple(sys.argv[1:]))
        )
        args = args or ["--help"]
        if "--help" in args:
            app.info.help = self.__help__()
        try:
            return get_command(app).main(
                args=list(args),
                prog_name=self.name,
                standalone_mode=False,
            )
        except typer.TyperException as error:
            raise CliUsageError(error.format_message()) from error
        except SystemExit as exit_status:
            if exit_status.code:
                raise CliUsageError("Shell completion failed") from exit_status
            return None
