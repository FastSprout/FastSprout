"""Select interfaces without loading their SDKs or starting adapters."""

from typing import overload

from fastsprout.core import FastSproutError

from .datas import selected_action
from .declaration import Binding, BoundAction
from .decorator import ActionBinding
from .types import InterfaceGroup, InterfaceName

__all__ = ["all_in", "includes"]

GROUPS: dict[InterfaceGroup, frozenset[InterfaceName]] = {
    "network": frozenset(("rest", "web", "grpc", "mcp")),
    "console": frozenset(("cli", "tui")),
    "messaging": frozenset(("events",)),
}


class Interfaces(ActionBinding):
    def __init__(
        self,
        groups: tuple[InterfaceGroup, ...],
        exclude: set[InterfaceName] | None,
    ) -> None:
        unknown = set(groups).difference(GROUPS)
        if unknown:
            raise FastSproutError(
                f"Unknown interface groups: {sorted(unknown)}"
            )
        selected = frozenset[InterfaceName](
            name for group in groups or GROUPS for name in GROUPS[group]
        )
        if exclude and not exclude.issubset(selected):
            raise FastSproutError(
                f"Interfaces outside selection: {sorted(exclude - selected)}"
            )
        self.names: frozenset[InterfaceName] = selected.difference(
            exclude or ()
        )


@overload
def all_in[T](target: type[T], /) -> type[T]: ...
@overload
def all_in(
    *groups: InterfaceGroup, exclude: set[InterfaceName] | None = None
) -> ActionBinding: ...


def all_in(
    *groups: InterfaceGroup | type, exclude: set[InterfaceName] | None = None
) -> object:
    """Expose a service to all interfaces or the selected groups."""
    if len(groups) == 1 and isinstance(groups[0], type) and exclude is None:
        return Interfaces((), None).bind(groups[0])
    if any(not isinstance(group, str) for group in groups):
        raise FastSproutError(
            "Expected interface group names or a service class"
        )
    return Interfaces(
        tuple(group for group in groups if isinstance(group, str)), exclude
    )


def includes(
    action: BoundAction, name: InterfaceName, *explicit: Binding
) -> bool:
    if (
        explicit
        and (selected := selected_action(action, explicit[0])) is not None
    ):
        return selected
    declarations = (*action.bindings, *action.group_bindings)
    if any(binding in explicit for binding in declarations):
        return True
    return next(
        (
            name in binding.names
            for binding in declarations
            if isinstance(binding, Interfaces)
        ),
        False,
    )
