"""Each module activation supplies its own event publisher."""

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, Depends
from fastsprout.core.event import Event, Eventable, EventPublishable
from fastsprout.modular import Facade, Module


class Recorder:
    def __init__(self) -> None:
        self.events: list[Eventable] = []

    async def publish(self, *events: Eventable) -> None:
        self.events.extend(events)

    def configure(self, injector: DependencyInjector) -> None:
        injector.dependency_providers[EventPublishable] = lambda: self


@action
class AuditService:
    events: EventPublishable = Depends()

    @action
    async def record(self, event: Event) -> None:
        await self.events.publish(event)


class Audit(Facade):
    audit: AuditService


async def test_events_follow_the_active_module() -> None:
    first, second = Recorder(), Recorder()
    module = Module(Audit, configure=first.configure)
    other = Module(Audit, configure=second.configure)
    one, two = Event(), Event()

    async with module as source:
        await source.audit.record(one)
    async with other as source:
        await source.audit.record(two)

    assert first.events == [one]
    assert second.events == [two]
