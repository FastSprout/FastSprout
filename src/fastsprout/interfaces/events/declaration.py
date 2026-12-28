"""Map a broker payload to an action when Messaging starts."""

from fastsprout.interfaces.common.decorator import ActionBinding

from .event import Event

__all__ = ["Subscription", "event"]


class Subscription(ActionBinding):
    def __init__(self, event_types: tuple[type[Event], ...]) -> None:
        self.event_types = event_types


def event(event_type: type[Event], /) -> Subscription:
    """Subscribe a schema action without registering a global handler."""
    return Subscription((event_type,))
