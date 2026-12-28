"""Map event data to native inputs without forwarding handlers."""

import pytest

from fastsprout.actions import action
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.common import BoundAction, all_in
from fastsprout.interfaces.events import Event, EventBus, Events, event
from fastsprout.modular.implementation.exposure import actions


class ChangeEvent(Event):
    amount: int


class AmountSchema(BaseSchema):
    amount: int


async def test_delivery_shapes() -> None:
    # given
    bus = EventBus()
    binding = event(ChangeEvent)

    async def identity(message: ChangeEvent) -> ChangeEvent:
        return message

    async def trigger() -> AmountSchema:
        return AmountSchema(amount=7)

    def convert(request: AmountSchema, /) -> AmountSchema:
        return request

    actions = (
        BoundAction(identity, "identity", (), (binding,)),
        BoundAction(trigger, "trigger", (), (binding,)),
        BoundAction(convert, "convert", (), (binding,)),
    )
    message = ChangeEvent(amount=3)

    # when
    async with Events(lambda: bus).session().subscribe(actions):
        state = await bus.publish(message)
        done, pending = await state.wait(timeout=2)

    # then
    assert not pending
    assert any(value is message for value in done)
    assert AmountSchema(amount=7) in done
    assert AmountSchema(amount=3) in done


def test_reject_ambiguous_payload() -> None:
    async def combine(left: AmountSchema, right: AmountSchema) -> AmountSchema:
        return AmountSchema(amount=left.amount + right.amount)

    with pytest.raises(FastSproutError, match="one event payload"):
        Events().session().register(
            (BoundAction(combine, "combine", (), (event(ChangeEvent),)),)
        )


async def test_messaging_group_infers_only_typed_events() -> None:
    @all_in("messaging")
    class ChangesService:
        @action
        async def change(self, message: ChangeEvent) -> AmountSchema:
            return AmountSchema(amount=message.amount)

        @action
        async def unrelated(self, request: AmountSchema) -> AmountSchema:
            return request

    bus = EventBus()
    async with (
        Events(lambda: bus)
        .session()
        .subscribe(tuple(actions(ChangesService())))
    ):
        state = await bus.publish(ChangeEvent(amount=4))
        done, pending = await state.wait(timeout=2)
    assert not pending
    assert list(done) == [AmountSchema(amount=4)]
