from fastsprout.core.event import Event, Eventable


def test_transport_preserves_event_identity() -> None:
    event = Event()
    restored = Event.from_transport(event.model_dump_json(), event.__event_id__)

    assert isinstance(restored, Eventable)
    assert restored is not event
    assert restored.__event_id__ == event.__event_id__
