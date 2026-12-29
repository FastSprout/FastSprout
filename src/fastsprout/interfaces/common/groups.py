"""Select interfaces without loading their SDKs or starting adapters."""

from collections.abc import Set
from typing import Literal, overload

from fastsprout.actions.service.datas.types import DataSOperation
from fastsprout.core import FastSproutError

from .datas import DataSSelection, ServiceBinding, selected_action
from .declaration import Binding, BoundAction
from .decorator import ActionBinding
from .types import InterfaceGroup, InterfaceName

__all__ = ["all_in", "datas_names", "includes"]

GROUPS: dict[InterfaceGroup, frozenset[InterfaceName]] = {
    "network": frozenset(("rest", "web", "grpc", "mcp")),
    "console": frozenset(("cli", "tui")),
    "messaging": frozenset(("events",)),
}


class Interfaces(ServiceBinding):
    def __init__(
        self,
        groups: tuple[str, ...],
        exclude: Set[str] | None,
    ) -> None:
        unknown = set(groups).difference(GROUPS)
        if unknown:
            raise FastSproutError(
                f"Unknown interface groups: {sorted(unknown)}"
            )
        selected = frozenset[InterfaceName](
            name
            for group, names in GROUPS.items()
            if not groups or group in groups
            for name in names
        )
        if exclude and exclude - selected:
            raise FastSproutError(
                f"Interfaces outside selection: {sorted(exclude - selected)}"
            )
        self.names: frozenset[InterfaceName] = selected.difference(
            exclude or ()
        )


def datas_names(
    groups: tuple[str, ...], exclude: Set[str] | None
) -> frozenset[InterfaceName]:
    if "messaging" in groups:
        raise FastSproutError("Events require explicit subscriptions")
    names = Interfaces(groups or ("network", "console"), exclude).names
    if not names:
        raise FastSproutError("DataS selection excludes every interface")
    return names


class AllIn:
    """Expose a service to all interfaces or selected groups."""

    @overload
    def __call__[T](self, target: type[T], /) -> type[T]: ...
    @overload
    def __call__(
        self, *groups: InterfaceGroup, exclude: set[InterfaceName] | None = None
    ) -> ActionBinding: ...

    def __call__(
        self,
        *groups: InterfaceGroup | type,
        exclude: set[InterfaceName] | None = None,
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

    def datas(
        self,
        *groups: Literal["network", "console"],
        operations: set[DataSOperation] | frozenset[DataSOperation],
        exclude: set[InterfaceName] | None = None,
    ) -> DataSSelection:
        """Select DataS operations for network and console interfaces."""
        return DataSSelection(datas_names(groups, exclude), operations)


all_in: AllIn = AllIn()


def includes(
    action: BoundAction, name: InterfaceName, *explicit: Binding
) -> bool:
    if (
        selected := selected_action(
            action, name, explicit[0] if explicit else None
        )
    ) is not None:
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
