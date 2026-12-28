import pytest

from fastsprout.data.backend.sql import SQLQuery
from fastsprout.data.backend.sql.finalizer import SQLFinalizable
from fastsprout.data.events import CreateEvent
from fastsprout.data.router import DataR
from fastsprout.interfaces.events import EventBus
from fastsprout.testing.core import given, then, when

from .conftest import ItemEntity, JoinCustomerEntity, JoinOrderEntity


@pytest.mark.usefixtures("databases")
async def test_failed_explicit_rollback_never_commits_on_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    attempted: list[SQLFinalizable] = []
    rollback = SQLFinalizable.abort
    failure = RuntimeError("rollback failed")

    async def abort(flow: SQLFinalizable) -> None:
        attempted.append(flow)
        if len(attempted) == 1:
            raise failure
        await rollback(flow)

    monkeypatch.setattr(SQLFinalizable, "abort", abort)

    # when
    async with DataR() as data:
        await data.ability(JoinOrderEntity).create(
            JoinOrderEntity(id=4, customer_id=12, product_id=22)
        )
        await data.ability(JoinCustomerEntity).create(
            JoinCustomerEntity(id=12, name="New")
        )
        with pytest.raises(RuntimeError) as caught:
            await data.abort()
    async with DataR() as reader:
        orders = await reader.stream(SQLQuery(JoinOrderEntity)).to_list()
        customers = await reader.stream(SQLQuery(JoinCustomerEntity)).to_list()

    # then
    assert 4 not in {order.id for order in orders}
    assert 12 not in {customer.id for customer in customers}
    assert len(attempted) == 2
    assert caught.value is failure


@pytest.mark.usefixtures("signpost")
class TestTransactions:
    @when("rows are read before a write, before commit and after commit")
    async def reads(self) -> tuple[list[str], list[str], list[str]]:
        async with DataR() as data:
            initial = await data.stream(SQLQuery(ItemEntity)).to_list()
            await data.ability(ItemEntity).bulk_create(
                [ItemEntity(name="a"), ItemEntity(name="b")]
            )
            pending = await data.stream(SQLQuery(ItemEntity)).to_list()
        async with DataR() as data:
            committed = await data.stream(SQLQuery(ItemEntity)).to_list()
        return (
            [row.name for row in initial],
            sorted(row.name for row in pending),
            sorted(row.name for row in committed),
        )

    @then("one context sees its pending writes and clean exit commits them")
    def test_reads_and_writes_in_one_context(
        self, reads: tuple[list[str], list[str], list[str]]
    ) -> None:
        initial, pending, committed = reads
        assert initial == []
        assert pending == ["a", "b"]
        assert committed == pending

    @given("an item without an explicit integer identity")
    def item(self) -> ItemEntity:
        return ItemEntity(name="generated")

    @when("the item is created and read through a new DataR context")
    async def generated(
        self, item: ItemEntity
    ) -> tuple[bool, ItemEntity, ItemEntity | None]:
        had_id = "id" in vars(item)
        async with DataR() as data:
            created = await data.ability(ItemEntity).create(item)
        async with DataR() as data:
            found = await data.stream(SQLQuery(ItemEntity)).first()
        return had_id, created, found

    @then("the database supplies an identity that survives commit")
    def test_database_generates_integer_identity(
        self,
        item: ItemEntity,
        generated: tuple[bool, ItemEntity, ItemEntity | None],
    ) -> None:
        had_id, created, found = generated
        assert not had_id
        assert isinstance(created.id, int)
        assert created.id == item.id
        assert found is not None
        assert found.id == created.id

    @when("a write is rolled back by an exception or an explicit abort")
    async def aborted(
        self, bus: EventBus, explicit: bool
    ) -> RuntimeError | None:
        try:
            async with DataR(bus=bus) as data:
                await data.ability(ItemEntity).bulk_create(
                    [ItemEntity(name="x")]
                )
                if explicit:
                    await data.abort()
                else:
                    raise RuntimeError("boom")
        except RuntimeError as error:
            return error
        return None

    @pytest.mark.parametrize(
        "explicit", [False, True], ids=["exception", "abort"]
    )
    @then("rollback discards the write and its buffered creation event")
    async def test_rollback(
        self, bus: EventBus, explicit: bool, aborted: RuntimeError | None
    ) -> None:
        if explicit:
            assert aborted is None
        else:
            assert isinstance(aborted, RuntimeError)
            assert str(aborted) == "boom"
        assert [
            state async for state in await bus.get(CreateEvent[ItemEntity])
        ] == []
        async with DataR() as data:
            assert await data.stream(SQLQuery(ItemEntity)).to_list() == []

    @when("the same query is consumed twice in one context")
    async def repeated_reads(self) -> tuple[list[ItemEntity], list[ItemEntity]]:
        async with DataR() as data:
            first = await data.stream(SQLQuery(ItemEntity)).to_list()
            second = await data.stream(SQLQuery(ItemEntity)).to_list()
        return first, second

    @then("repeated stream registration reuses the context without errors")
    def test_repeated_stream_shares_session(
        self, repeated_reads: tuple[list[ItemEntity], list[ItemEntity]]
    ) -> None:
        assert repeated_reads == ([], [])

    @when("a closed router exits a second time")
    async def repeated_exit(self, bus: EventBus) -> list[str]:
        async with DataR(bus=bus) as data:
            await data.ability(ItemEntity).create(ItemEntity(name="once"))
        await data.__aexit__(None, None, None)
        return [
            state.event.entity.name
            async for state in await bus.get(CreateEvent[ItemEntity])
        ]

    @then("repeated exit neither repeats commit nor republishes its events")
    def test_repeated_exit(self, repeated_exit: list[str]) -> None:
        assert repeated_exit == ["once"]
