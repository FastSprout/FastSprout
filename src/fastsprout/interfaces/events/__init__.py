"""Event contracts and runtime interfaces."""

from collections.abc import Callable
from importlib import import_module
from typing import TYPE_CHECKING

from fastsprout.core.exceptions import FastSproutError

from .consts import ALL_COMPLETED, FIRST_COMPLETED, FIRST_EXCEPTION
from .declaration import Subscription
from .declaration import event as event_binding
from .event import (
    Event,
    EventResult,
    EventState,
    EventStatesGroup,
    ScheduleEvent,
)

event: Callable[[type[Event]], Subscription] = event_binding

__all__ = [
    "ALL_COMPLETED",
    "FIRST_COMPLETED",
    "FIRST_EXCEPTION",
    "Event",
    "EventBus",
    "EventResult",
    "EventState",
    "EventStatesGroup",
    "Events",
    "ScheduleEvent",
    "event",
    "pub",
    "sub",
]


class EventAttributeError(FastSproutError, AttributeError):
    """Comply with Python's module attribute lookup protocol."""


def __dir__() -> list[str]:
    return sorted(set(globals()).union(__all__))


if TYPE_CHECKING:
    from .adapter import Events
    from .bus import EventBus
    from .decorators import pub, sub
else:

    def __getattr__(name: str) -> object:
        if name == "Events":
            module = ".adapter"
        elif name == "EventBus":
            module = ".bus"
        elif name in ("pub", "sub"):
            module = ".decorators"
        else:
            raise EventAttributeError(
                f"module {__name__!r} has no attribute {name!r}"
            )
        # Load broker dependencies only when their exports are requested.
        # pylint: disable-next=lazy-import
        value: object = getattr(import_module(module, __name__), name)
        globals()[name] = value
        return value
