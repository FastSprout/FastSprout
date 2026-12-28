"""Map the shared action hierarchy to interactive command paths."""

import shlex
from collections.abc import Iterable
from sys import modules
from types import ModuleType

from pydantic import BaseModel
from rich.text import Text

from fastsprout.core import FastSproutError
from fastsprout.core.action import CallableActionable
from fastsprout.interfaces.common.groups import includes
from fastsprout.interfaces.common.implementation.datas.models import (
    model_action,
)

from ...common import BoundAction
from ...common.datas import selected_action
from ...common.implementation.contract import action_contract
from ...common.implementation.inputs import positional_input, request_model
from ...common.implementation.options import parse_options
from ...common.implementation.views import ViewActions
from ...common.terminal import cli_binding
from .. import tui

__all__ = ["Command", "discover"]


class Command:
    def __init__(self, action: BoundAction) -> None:
        action = model_action(action)
        contract = action_contract(action)
        owner = getattr(action.action, "bound_owner", None)
        self.source: object = getattr(type(owner), action.name, action.action)
        self.reference: object = action.action
        if isinstance(owner, ModuleType):
            self.reference = self.source = getattr(
                modules.get(owner.__name__), action.name, action.action
            )
        self.path: str = "/" + " ".join(contract.hierarchy)
        self.description: str = contract.description or ""
        self.model: type[BaseModel] | None = request_model(
            action, contract.signature
        )
        self.invoke: CallableActionable[..., object] = action.action
        self.key: str | None = None
        if self.model is not None:
            parameter = next(iter(contract.signature.parameters.values()))
            if not positional_input(action, parameter):
                self.key = parameter.name

    def complete(self, text: str) -> str:
        head, space, tail = text.rpartition(" ")
        if " --" in text and not tail.startswith("--"):
            return text
        if not space or not tail.startswith("--"):
            return self.path + " "
        fields = self.model.model_fields if self.model else {}
        flags = ("--" + name.replace("_", "-") for name in fields)
        return (
            head
            + " "
            + next(
                (flag + " " for flag in flags if flag.startswith(tail)), tail
            )
        )

    def parse(self, options: str) -> dict[str, object]:
        if self.model is None:
            raise FastSproutError("This action takes no options")
        return parse_options(self.model, shlex.split("--" + options))

    def help_text(self) -> Text:
        fields = self.model.model_fields if self.model else {}
        return Text(
            " ".join(
                [
                    self.path,
                    self.description,
                    *("--" + key.replace("_", "-") for key in fields),
                ]
            )
        )

    def call(self, request: BaseModel | None) -> object:
        if request is None:
            return self.invoke()
        if self.key is None:
            return self.invoke(request)
        return self.invoke(**{self.key: request})


def visible(action: BoundAction, actions: Iterable[BoundAction]) -> bool:
    if isinstance(actions, ViewActions):
        return selected_action(action, "tui", tui) is not False
    return includes(action, "tui", tui, cli_binding)


def discover(actions: Iterable[BoundAction]) -> dict[str, Command]:
    commands: dict[str, Command] = {}
    for action in actions:
        if not visible(action, actions):
            continue
        if any(group.crud for group in action.groups) and not getattr(
            action.action, "bound_owner", None
        ):
            continue
        command = Command(action)
        if any(
            (path + " ").startswith(command.path + " ")
            or (command.path + " ").startswith(path + " ")
            for path in commands
        ):
            raise FastSproutError(f"Conflicting TUI command: {command.path}")
        commands[command.path] = command
    return commands
