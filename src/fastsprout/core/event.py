"""Event identity and publishing contracts shared by Data and interfaces."""

from contextvars import ContextVar
from typing import ClassVar, Protocol, Self, runtime_checkable
from uuid import UUID, uuid4

from pydantic import ConfigDict, PrivateAttr

from .schema import BaseSchema

__all__ = ["Event", "EventPublishable", "Eventable", "transport_projection"]


@runtime_checkable
class Eventable(Protocol):
    @property
    def __event_id__(self) -> UUID: ...


# The public event base name is part of the broker topic identity.
# pylint: disable-next=schema-class-name
class Event(BaseSchema):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        arbitrary_types_allowed=True
    )
    # Pydantic requires private attribute names to start with an underscore.
    _event_id: UUID = PrivateAttr(default_factory=uuid4)  # pylint: disable=private-name

    @property
    def __event_id__(self) -> UUID:
        return self._event_id

    @classmethod
    def from_transport(cls, payload: str, event_id: UUID) -> Self:
        """Restore the sender's identity when decoding a transported event."""
        event = (
            cls.model_validate_json(payload, extra="ignore")
            if transport_projection.get() is cls
            else cls.model_validate_json(payload)
        )
        event.__pydantic_private__ = dict(
            event.__pydantic_private__ or {}, _event_id=event_id
        )
        return event


transport_projection: ContextVar[type[Event] | None] = ContextVar(
    "fastsprout_event_projection", default=None
)


class EventPublishable(Protocol):
    async def publish(self, *events: Eventable) -> object: ...
