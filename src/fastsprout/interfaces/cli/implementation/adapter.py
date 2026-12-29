"""Build the Typer command tree from the active modules."""

import sys
from collections.abc import AsyncIterable, Callable, Iterable, Sequence
from inspect import isawaitable
from typing import Annotated, Literal

import typer
from pydantic_core import to_json
from rich.console import Console
from typer.main import get_command

from fastsprout.core import FastSproutError
from fastsprout.interfaces.common.groups import includes
from fastsprout.interfaces.common.implementation.datas.models import (
    model_action,
)

from ...common import BoundAction
from ...common.implementation.contract import action_contract
from ...common.implementation.help import HelpText
from ...common.implementation.options import callback
from ...common.implementation.result import result_view
from ...common.implementation.selection import TerminalSelection
from ..declaration import CLIUsageError, arguments, command

__all__ = ["CLI"]


def options(
    output: Annotated[
        Literal["json", "rich"] | None,
        typer.Option(help="Rich in a terminal, JSON when redirected."),
    ] = None,
) -> None:
    """Typer passes root options to the result callback after command selection."""


def render(value: object, console: Console | None) -> None:
    if console is None:
        typer.echo(to_json(value))
    else:
        console.print(result_view(value))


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
        if not includes(action, "cli", command):
            continue
        action = model_action(action)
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


class CLI(TerminalSelection):
    __doc__ = HelpText(
        "Run one command on Boot's event loop and print its result."
    )

    def __init__(
        self, *, args: Sequence[str] | None = None, name: str | None = None
    ) -> None:
        super().__init__()
        self.args = args
        self.name = name

    @property
    def command_args(self) -> Sequence[str]:
        """Resolve arguments at invocation time, including Boot overrides."""
        if self.args is not None:
            return self.args
        return arguments.get(tuple(sys.argv[1:]))

    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        result = self.parse(application(actions))
        if isawaitable(result):
            await result

    def parse(self, app: typer.Typer) -> object:
        args = self.command_args or ["--help"]
        if "--help" in args:
            app.info.help = self.__help__()
        try:
            return get_command(app).main(
                args=list(args),
                prog_name=self.name,
                standalone_mode=False,
            )
        except typer.TyperException as error:
            raise CLIUsageError(error.format_message()) from error
        except SystemExit as exit_status:
            if exit_status.code and not isinstance(
                exit_status.__context__, BrokenPipeError
            ):
                raise CLIUsageError("Shell completion failed") from exit_status
            return None
