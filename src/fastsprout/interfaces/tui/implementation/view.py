"""Compose active module capabilities with native Textual widgets."""

from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import ClassVar, Literal, get_args

from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widget import Widget
from textual.widgets import Button, Label

from fastsprout.actions.action.group_ownership import is_native_group
from fastsprout.actions.service import DataS
from fastsprout.core import FastSproutError

from ...common import bindings
from ...common.datas import selected_operations
from ...common.implementation.views import ViewActions
from ...common.protocols.facadeable import Facadeable
from .. import tui
from ..protocols.recordable import Recordable
from .crud import Records

__all__ = [
    "ActionButton",
    "ComposeResult",
    "Horizontal",
    "Vertical",
    "View",
    "components",
    "layout",
    "select_operation",
    "shortcuts",
]

type Shortcut = Literal[
    "a",
    "b",
    "c",
    "d",
    "e",
    "f",
    "g",
    "h",
    "i",
    "j",
    "k",
    "l",
    "m",
    "n",
    "o",
    "p",
    "q",
    "r",
    "s",
    "t",
    "u",
    "v",
    "w",
    "x",
    "y",
    "z",
    "f1",
    "f2",
    "f3",
    "f4",
    "f5",
    "f6",
    "f7",
    "f8",
    "f9",
    "f10",
    "f11",
    "f12",
    "ctrl+a",
    "ctrl+b",
    "ctrl+c",
    "ctrl+d",
    "ctrl+e",
    "ctrl+f",
    "ctrl+g",
    "ctrl+h",
    "ctrl+i",
    "ctrl+j",
    "ctrl+k",
    "ctrl+l",
    "ctrl+m",
    "ctrl+n",
    "ctrl+o",
    "ctrl+p",
    "ctrl+r",
    "ctrl+s",
    "ctrl+t",
    "ctrl+u",
    "ctrl+v",
    "ctrl+w",
    "ctrl+x",
    "ctrl+y",
    "ctrl+z",
    "dd",
    "gg",
    "G",
    "N",
    "/",
    "?",
    ":",
    "enter",
    "space",
    "delete",
]
type ComposeResult = Iterable[object]


class View:
    """Yield included facades, their groups, actions and Textual widgets."""

    BINDINGS: ClassVar[
        Sequence[tuple[Shortcut, Callable[..., object], str]]
    ] = ()
    actions: ViewActions
    selections: dict[int, Records]

    def get[F: Facadeable](self, facade: type[F]) -> F:
        instance = self.actions.facades.get(facade)
        if not isinstance(instance, facade):
            raise FastSproutError(f"Include the module for {facade.__name__}")
        return instance

    def compose(self) -> ComposeResult:
        return self.actions.facades


class ActionButton(Button):
    def __init__(self, path: str) -> None:
        super().__init__(path)
        self.path: str = path


def components(
    item: object, view: View, paths: dict[int, str], vim: bool
) -> Iterator[Widget]:
    if isinstance(item, Widget):
        yield item
    elif isinstance(item, View):
        yield from layout(item, view.actions, paths, vim)
    elif isinstance(item, type) or is_native_group(item):
        yield from children(owner_for(view, item), view, paths, vim)
    elif id(item) in paths:
        yield ActionButton(paths[id(item)])
    else:
        yield from select_operation(item, view, vim)


def owner_for(view: View, item: object) -> object:
    if isinstance(item, type):
        return view.get(item)
    for facade in view.actions.facades.values():
        for group in groups(view, facade):
            if item is group:
                return group
    raise FastSproutError("Use a service from an included facade")


def groups(view: View, owner: object) -> Iterator[object]:
    for _, member in view.actions.members(owner):
        if is_native_group(member):
            yield member
            yield from groups(view, member)


def select_operation(item: object, view: View, vim: bool) -> Iterator[Widget]:
    for facade in view.actions.facades.values():
        for group in groups(view, facade):
            if isinstance(group, DataS):
                name = next(
                    (
                        key
                        for key in group.operations
                        if getattr(group, key) is item
                    ),
                    None,
                )
                if name:
                    yield from include_operation(view, group, name, vim)
                    return
    raise FastSproutError(f"Unknown view component: {item!r}")


def include_operation(
    view: View, group: Recordable, name: str, vim: bool
) -> Iterator[Widget]:
    selected = selected_operations(bindings(type(group)), "tui", tui)
    if selected is not None and name not in selected:
        raise FastSproutError(
            f"TUI operation {name} is disabled on {type(group).__name__}"
        )
    records = view.selections.get(id(group))
    if records is None:
        records = Records(group, vim)
        records.operations = frozenset({name})
        view.selections[id(group)] = records
        yield records
    else:
        records.operations = records.operations | {name}


def children(
    owner: object, view: View, paths: dict[int, str], vim: bool
) -> Iterator[Widget]:
    members = tuple(value for _, value in view.actions.members(owner))
    if isinstance(owner, DataS):
        yield Records(owner, vim)
    if members:
        with VerticalScroll(classes="action-group"):
            yield Label(
                type(owner)
                .__name__.removesuffix("Facade")
                .removesuffix("Service")
            )
            for member in members:
                yield from components(member, view, paths, vim)


def layout(
    view: View, actions: ViewActions, paths: dict[int, str], vim: bool
) -> Iterator[Widget]:
    view.actions = actions
    view.selections = {}
    for item in view.compose():
        yield from components(item, view, paths, vim)


def shortcuts(view: View) -> dict[str, tuple[Callable[..., object], str]]:
    result: dict[str, tuple[Callable[..., object], str]] = {}
    for key, action, label in view.BINDINGS:
        if key in result or key not in get_args(Shortcut.__value__):
            raise FastSproutError(
                f"Invalid or duplicate shortcut {key}: {result.get(key)} and {label}"
            )
        result[key] = (action, label)
    return result
