"""Select service operations independently for each interface."""

from collections.abc import Iterable

from fastsprout.actions import DataS
from fastsprout.actions.service.datas.types import (
    DATAS_OPERATIONS,
    DataSOperation,
    check_operations,
)
from fastsprout.core.exceptions import FastSproutError, FastSproutTypeError

from .declaration import (
    Binding,
    BoundAction,
    attach_binding,
    bindings,
    declare_action,
)
from .implementation.datas.actions import CRUD_BINDING

__all__ = [
    "DataSInterface",
    "DataSSelection",
    "selected_action",
    "selected_operations",
]


class DataSSelection(Binding):
    def __init__(
        self,
        interface: Binding,
        operations: set[DataSOperation] | frozenset[DataSOperation],
    ) -> None:
        if not isinstance(operations, (set, frozenset)):
            raise FastSproutTypeError(
                "operations must be a set of operation names"
            )
        self.interface = interface
        self.operations: frozenset[DataSOperation] = frozenset(operations)
        check_operations(self.operations)

    def __call__[Service: DataS](
        self, target: type[Service], /
    ) -> type[Service]:
        if (
            not isinstance(target, type)
            or not issubclass(target, DataS)
            or target is DataS
        ):
            raise FastSproutError(
                "Selected operations require a DataS service subclass"
            )
        if CRUD_BINDING not in bindings(target):
            attach_binding(target, CRUD_BINDING)
        return declare_action(target, self)


class DataSInterface(Binding):
    def datas(
        self, *, operations: set[DataSOperation] | frozenset[DataSOperation]
    ) -> DataSSelection:
        """Expose only the selected DataS operations on this interface."""
        return DataSSelection(self, operations)


def selected_operations(
    declarations: Iterable[Binding], interface: Binding
) -> frozenset[DataSOperation] | None:
    return next(
        (
            item.operations
            for item in declarations
            if isinstance(item, DataSSelection) and item.interface is interface
        ),
        None,
    )


def selected_action(action: BoundAction, interface: Binding) -> bool | None:
    operations = selected_operations(action.group_bindings, interface)
    if operations is None:
        return None
    if (
        action.name not in DATAS_OPERATIONS
        or not action.groups
        or not action.groups[-1].crud
    ):
        return True
    return action.name in operations
