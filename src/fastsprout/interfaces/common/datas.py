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
from .decorator import ActionBinding
from .implementation.datas.actions import CRUD_BINDING
from .types import InterfaceName

__all__ = [
    "DataSInterface",
    "DataSSelection",
    "ServiceBinding",
    "selected_action",
    "selected_operations",
]


class DataSSelection(Binding):
    def __init__(
        self,
        interface: Binding | frozenset[InterfaceName],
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
        if isinstance(self.interface, frozenset):
            self.check_groups(target, self.interface)
        if CRUD_BINDING not in bindings(target):
            attach_binding(target, CRUD_BINDING)
        return declare_action(target, self)

    @staticmethod
    def check_groups(target: type, names: frozenset[InterfaceName]) -> None:
        for other in bindings(target):
            if isinstance(other, DataSSelection) and isinstance(
                other.interface, frozenset
            ):
                if overlap := names & other.interface:
                    raise FastSproutError(
                        f"Duplicate DataS selections for {sorted(overlap)}"
                    )


class DataSInterface(Binding):
    def datas(
        self, *, operations: set[DataSOperation] | frozenset[DataSOperation]
    ) -> DataSSelection:
        """Expose only the selected DataS operations on this interface."""
        return DataSSelection(self, operations)


class ServiceBinding(ActionBinding, DataSInterface):
    """Expose native actions or selected DataS operations."""

    def bind(self, target: object) -> object:
        if (
            isinstance(target, type)
            and issubclass(target, DataS)
            and CRUD_BINDING not in bindings(target)
        ):
            attach_binding(target, CRUD_BINDING)
        return super().bind(target)


def selected_operations(
    declarations: Iterable[Binding],
    name: InterfaceName,
    interface: Binding | None,
) -> frozenset[DataSOperation] | None:
    grouped = None
    for item in declarations:
        if not isinstance(item, DataSSelection):
            continue
        if item.interface is interface:
            return item.operations
        if isinstance(item.interface, frozenset) and name in item.interface:
            grouped = item.operations
    return grouped


def selected_action(
    action: BoundAction, name: InterfaceName, interface: Binding | None
) -> bool | None:
    operations = selected_operations(action.group_bindings, name, interface)
    if operations is None:
        return None
    if (
        action.name not in DATAS_OPERATIONS
        or not action.groups
        or not action.groups[-1].crud
    ):
        return True
    return action.name in operations
