from abc import abstractmethod
from contextlib import AbstractAsyncContextManager
from typing import Protocol, runtime_checkable

from fastsprout.core.event import Eventable, EventPublishable
from fastsprout.data.entity import Signpostable

from .finalizable import Finalizable

__all__ = ["Backendable"]


@runtime_checkable
class Backendable[T, F: Finalizable](Protocol):
    def __init__(
        self,
        /,
        signpost: Signpostable[T],
        *,
        bus: EventPublishable | None = None,
    ) -> None: ...

    @abstractmethod
    def bind(self) -> AbstractAsyncContextManager[F]:
        """Open this backend for the current context; exit releases it."""

    def transaction(self) -> AbstractAsyncContextManager[T]: ...

    @property
    def with_events(self) -> bool: ...

    async def publish_to_bus(self, /, *events: Eventable) -> None: ...
