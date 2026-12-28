"""SQL events follow their transaction and report failures after commit."""

import pytest

from fastsprout.core import FastSproutError
from fastsprout.data.backend.sql import SQLQuery
from fastsprout.data.backend.sql.data_backend import SQLDataBackend
from fastsprout.data.backend.sql.finalizer import PostCommitError
from fastsprout.data.events import DeleteEvent
from fastsprout.data.router import DataR
from fastsprout.interfaces.events import EventBus

from .conftest import ItemEntity


@pytest.mark.usefixtures("signpost")
@pytest.mark.parametrize("rolled_back", [False, True])
async def test_nested_event_scope_follows_savepoint_result(
    bus: EventBus, rolled_back: bool
) -> None:
    failure = RuntimeError("roll back the savepoint")
    async with DataR(bus=bus) as data:
        backend = SQLDataBackend(
            data.__init_bindings__.add(ItemEntity), bus=bus
        )
        async with backend.transaction():
            await backend.publish_to_bus(DeleteEvent[int](id=1))
            try:
                async with backend.transaction():
                    await backend.publish_to_bus(DeleteEvent[int](id=2))
                    if rolled_back:
                        raise failure
            except RuntimeError as error:
                assert error is failure
            await backend.publish_to_bus(DeleteEvent[int](id=3))

        assert not [state async for state in await bus.get(DeleteEvent[int])]

    events = [state.event.id async for state in await bus.get(DeleteEvent[int])]
    assert events == ([1, 3] if rolled_back else [1, 2, 3])


@pytest.mark.usefixtures("signpost")
async def test_commit_publishes_remaining_events_after_failure() -> None:
    failure = ValueError("publication failed")
    published: list[str] = []

    async def broken() -> None:
        raise failure

    async def remaining() -> None:
        published.append("remaining")

    with pytest.raises(PostCommitError, match="committed") as caught:
        async with DataR() as data:
            backend = SQLDataBackend(data.__init_bindings__.add(ItemEntity))
            async with backend.bind() as flow:
                flow.db_session.add(ItemEntity(name="committed"))
                flow.after_commit.extend((broken, remaining))

    async with DataR() as data:
        items = await data.stream(SQLQuery(ItemEntity)).to_list()

    assert [item.name for item in items] == ["committed"]
    assert published == ["remaining"]
    assert isinstance(cause := caught.value.__cause__, ExceptionGroup)
    assert cause.exceptions == (failure,)


@pytest.mark.usefixtures("signpost")
async def test_events_require_an_active_sql_transaction(bus: EventBus) -> None:
    async with DataR(bus=bus) as data:
        backend = SQLDataBackend(
            data.__init_bindings__.add(ItemEntity), bus=bus
        )
        with pytest.raises(
            FastSproutError, match="require an active transaction"
        ):
            await backend.publish_to_bus(DeleteEvent[int](id=1))

    assert not [state async for state in await bus.get(DeleteEvent[int])]


@pytest.mark.usefixtures("signpost")
async def test_backend_without_publisher_does_not_enable_events() -> None:
    async with DataR() as data:
        signpost = data.__init_bindings__.add(ItemEntity)
        assert not SQLDataBackend(signpost).with_events
        assert SQLDataBackend(signpost, bus=None).bus is None
