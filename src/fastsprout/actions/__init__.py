"""Native actions and their optional composition layers."""

from importlib import import_module
from typing import TYPE_CHECKING

from fastsprout.core.exceptions import FastSproutError

from .action import Action, FunctionAction, action

__all__ = [
    "Action",
    "DataS",
    "DataSable",
    "ForkResult",
    "FunctionAction",
    "Join",
    "Page",
    "Service",
    "Workflow",
    "WriteOperation",
    "action",
]


class ActionAttributeError(FastSproutError, AttributeError):
    """Comply with Python's module attribute lookup protocol."""


def __dir__() -> list[str]:
    return sorted(set(globals()).union(__all__))


if TYPE_CHECKING:
    from .service import DataS, DataSable, Service
    from .service.datas import Page, WriteOperation
    from .service.datas.join import Join
    from .workflows import ForkResult, Workflow
else:

    def __getattr__(name: str) -> object:
        if name in ("DataS", "DataSable", "Service"):
            module = ".service"
        elif name in ("Page", "WriteOperation"):
            module = ".service.datas"
        elif name == "Join":
            module = ".service.datas.join"
        elif name in ("ForkResult", "Workflow"):
            module = ".workflows"
        else:
            raise ActionAttributeError(
                f"module {__name__!r} has no attribute {name!r}"
            )
        # Keep DataS and its SQL dependencies optional when importing Actions.
        # pylint: disable-next=lazy-import
        value: object = getattr(import_module(module, __name__), name)
        globals()[name] = value
        return value
