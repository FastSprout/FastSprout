"""Select DataS operations for REST without changing the service."""

from fastsprout.actions import DataS
from fastsprout.actions.service.datas.types import (
    DATAS_OPERATIONS,
    DataSOperation,
)
from fastsprout.interfaces.common import BoundAction, bindings

from .binding import RouteBinding

__all__ = ["selected_action", "selected_operations"]


def selected_operations(service: type) -> frozenset[DataSOperation] | None:
    return next(
        (
            binding.operations
            for binding in bindings(service)
            if isinstance(binding, RouteBinding)
            and binding.operations is not None
        ),
        None,
    )


def selected_action(action: BoundAction) -> bool:
    owner = getattr(
        action.action,
        "binding_owner",
        getattr(
            action.action,
            "bound_owner",
            getattr(action.action, "__self__", None),
        ),
    )
    if isinstance(owner, DataS) and action.name in DATAS_OPERATIONS:
        selected = selected_operations(type(owner))
        return selected is None or action.name in selected
    return True
