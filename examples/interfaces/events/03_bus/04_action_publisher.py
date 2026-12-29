"""Publish an event from a service and choose its bus when opening the module."""

import asyncio

from fastsprout.actions import action
from fastsprout.core import BaseSchema, DependencyInjector, Depends
from fastsprout.core.event import Event, EventPublishable
from fastsprout.interfaces.events import EventBus
from fastsprout.modular import Facade, Module


class OrderSchema(BaseSchema):
    number: int


class OrderConfirmedEvent(Event):
    number: int


@action
class OrdersService:
    events: EventPublishable = Depends()

    @action
    async def confirm(self, order: OrderSchema) -> OrderSchema:
        await self.events.publish(OrderConfirmedEvent(number=order.number))
        return order


class Sales(Facade):
    orders: OrdersService


async def main() -> None:
    bus = EventBus()

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[EventPublishable] = lambda: bus

    async with Module(Sales, configure=configure) as sales:
        await sales.orders.confirm(OrderSchema(number=42))

    states = await bus.get(OrderConfirmedEvent)
    print("Confirmed order:", (await anext(states)).event.number)


if __name__ == "__main__":
    asyncio.run(main())
