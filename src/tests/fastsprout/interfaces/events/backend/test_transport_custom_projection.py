"""Inherited delivery respects custom parent decoders."""

import json
from typing import ClassVar, Self
from uuid import UUID

import pytest
from pydantic import ConfigDict, ValidationError

from fastsprout.interfaces.events import Event
from fastsprout.interfaces.events.backend.implementation.transport_broker import (
    EventMessage,
    event_route,
    event_types,
)

from .test_transport_inheritance import Transport


class ParentEvent(Event):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")
    payloads: ClassVar[list[str]] = []
    parent_value: int

    @classmethod
    def from_transport(cls, payload: str, event_id: UUID) -> Self:
        cls.payloads.append(payload)
        return super().from_transport(payload, event_id)


class ChildEvent(ParentEvent):
    child_value: int


async def test_redelivery_of_retained_event_does_not_repeat_handlers() -> None:
    broker = Transport()
    received: list[ParentEvent] = []

    async def parent(event: ParentEvent) -> None:
        received.append(event)

    broker.subscribe(ParentEvent, parent)
    event = ChildEvent(parent_value=1, child_value=2)
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=tuple(event_route(kind) for kind in event_types(event)),
        payload=event.model_dump_json(),
    )

    await broker.receivers[ParentEvent](message)
    await broker.receivers[ParentEvent](message)

    assert len(received) == 1
    await broker.stop()


async def test_custom_parent_decoder_accepts_child_extra_fields() -> None:
    broker = Transport()
    received: list[int] = []

    async def consume(event: ParentEvent) -> None:
        received.append(event.parent_value)

    broker.subscribe(ParentEvent, consume)
    event = ChildEvent(parent_value=1, child_value=2)
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=tuple(event_route(kind) for kind in event_types(event)),
        payload=event.model_dump_json(),
    )

    try:
        await broker.receivers[ParentEvent](message)
        assert received == [1]
        assert json.loads(ParentEvent.payloads[-1])["child_value"] == 2
    finally:
        await broker.stop()

    with pytest.raises(ValidationError):
        ParentEvent.from_transport(message.payload, message.event_id)


async def test_projection_is_reset_when_decoder_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broker = Transport()

    async def consume(event: ParentEvent) -> None:
        pass

    def fail(
        cls: type[ParentEvent], payload: str, event_id: UUID
    ) -> ParentEvent:
        raise ValueError("decode failed")

    broker.subscribe(ParentEvent, consume)
    event = ChildEvent(parent_value=1, child_value=2)
    message = EventMessage(
        event_id=event.__event_id__,
        event_types=tuple(event_route(kind) for kind in event_types(event)),
        payload=event.model_dump_json(),
    )

    with monkeypatch.context() as patch:
        patch.setattr(ParentEvent, "from_transport", classmethod(fail))
        with pytest.raises(ValueError, match="decode failed"):
            await broker.receivers[ParentEvent](message)

    with pytest.raises(ValidationError):
        ParentEvent.from_transport(message.payload, message.event_id)
    await broker.stop()


def test_normal_decoding_does_not_add_validation_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    event = ChildEvent(parent_value=1, child_value=2)
    validate = ChildEvent.model_validate_json

    def decode(payload: str) -> ChildEvent:
        return validate(payload)

    monkeypatch.setattr(ChildEvent, "model_validate_json", decode)
    restored = ChildEvent.from_transport(
        event.model_dump_json(), event.__event_id__
    )
    assert restored == event
    assert restored.__event_id__ == event.__event_id__
