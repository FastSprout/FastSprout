from abc import ABC

from fastsprout.core.event import Eventable, EventPublishable
from fastsprout.data.entity import Signpostable

from ..protocols import Backendable, Finalizable
from .bound_signpost import BoundSignpost

__all__ = ["BaseDataBackend"]


class BaseDataBackend[T, F: Finalizable](Backendable[T, F], ABC):
    """Base class for data backends.

    Class hierarchy may be abstract (framework machinery like SQLDataBackend
    and capability mixins), but only concrete classes - all type
    parameters bound, no abstract methods left - can be instantiated.
    """

    def __init__(
        self,
        /,
        signpost: Signpostable[T],
        *,
        bus: EventPublishable | None = None,
    ) -> None:
        self.signpost = signpost
        self.bus = bus

    @property
    def with_events(self) -> bool:
        return self.bus is not None

    def check_stream_context(self) -> None:
        if isinstance(self.signpost, BoundSignpost):
            self.signpost.context.check()

    async def publish_to_bus(self, /, *events: Eventable) -> None:
        if self.bus is not None:
            await self.bus.publish(*events)
