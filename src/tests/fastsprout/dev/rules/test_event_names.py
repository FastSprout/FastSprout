"""Check event names through public imports and generic bases."""

from pathlib import Path

from tests.tools.test_pylint import lint


def test_event_suffix_follows_fastsprout_bases_only(package: Path) -> None:
    path = package / "event_names.py"
    path.write_text(
        "from fastsprout.interfaces.events import Event as Base, ScheduleEvent\n"
        "from fastsprout.data.events import CreateEvent\n"
        "class Created(Base): pass\n"
        "class CreatedEvent(Base): pass\n"
        "class Child(CreatedEvent): pass\n"
        "class Reminder(ScheduleEvent): pass\n"
        "class NewItem(CreateEvent[object]): pass\n"
        "class Event: pass\n"
        "class Unrelated(Event): pass\n"
    )

    assert lint(
        path, "--disable=all", "--enable=event-class-name,schema-class-name"
    ) == [("event-class-name", line) for line in (3, 5, 6, 7)]
