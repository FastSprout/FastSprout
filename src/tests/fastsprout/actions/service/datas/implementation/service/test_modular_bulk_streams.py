import asyncio
import sys
from collections.abc import AsyncIterator, Generator
from contextlib import aclosing, closing

import pytest

from fastsprout.actions import DataS
from fastsprout.core import (
    DependencyInjector,
    Depends,
    FastSproutError,
)
from fastsprout.data.utils.iterable import resolve_any_iterable
from fastsprout.modular import Facade, Module

from ...common import Record
from .modular_fixtures import Public, Settings, current_settings
from .modular_fixtures import modular_records as modular_records
from .modular_fixtures import resource_errors as resource_errors


class PreparedPublic(Facade):
    records: DataS[Record]

    def __init__(self, records: DataS[Record] = Depends()) -> None:
        self.records = records
        self.pending = records.bulk_create([Record(name="prepared")])


class TestModularBulkStreams:
    async def test_concurrent_waiters_share_one_bulk_result(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        iterating = asyncio.Event()
        second_waiter = asyncio.Event()
        release = asyncio.Event()

        async def values() -> AsyncIterator[Record]:
            iterating.set()
            await release.wait()
            yield Record(name="example")

        async with module as public:
            result = public.records.bulk_create(values()).to_list()

            async def collect() -> list[Record]:
                second_waiter.set()
                return await result

            # when
            async with asyncio.timeout(2), asyncio.TaskGroup() as tasks:
                first = tasks.create_task(result.resolve())
                await iterating.wait()
                second = tasks.create_task(collect())
                await second_waiter.wait()
                release.set()

        # then
        assert first.result() is second.result()
        assert [row.name for row in first.result()] == ["example"]
        assert seen == [7, -7]

    @pytest.mark.parametrize("asynchronous", [False, True])
    async def test_early_close_releases_bulk_input(
        self, records: DataS[Record], asynchronous: bool
    ) -> None:
        # given
        events: list[str] = []

        def source() -> Generator[Record, None, None]:
            events.append("open")
            try:
                yield Record(name="first")
                events.append("read second")
                yield Record(name="second")
            finally:
                events.append("close")

        async def async_source() -> AsyncIterator[Record]:
            with closing(source()) as values:
                for value in values:
                    yield value

        def configure(injector: DependencyInjector) -> None:
            injector.dependency_providers[DataS[Record]] = lambda: DataS(
                Record, chunk_size=1
            )

        async with Module(Public, configure=configure) as public:
            values = async_source() if asynchronous else source()
            stream = public.records.bulk_create(values)
            assert events == []

            # when
            async with aclosing(resolve_any_iterable(stream)) as items:
                assert (await anext(items)).name == "first"

            # then
            assert events == ["open", "close"]

    async def test_plain_bulk_uses_calling_task(
        self, records: DataS[Record]
    ) -> None:
        # given
        seen: list[asyncio.Task[object] | None] = []

        async def check() -> None:
            seen.append(asyncio.current_task())

        service = DataS(Record, dependencies=[Depends(check)])
        caller = asyncio.current_task()

        # when
        await service.bulk_create([Record(name="example")]).to_list()

        # then
        assert seen == [caller]

    async def test_bulk_prepared_before_activation_uses_module_scope(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        prepared = Module(
            PreparedPublic, Settings(value=7), configure=module.configure
        )
        async with prepared as public:
            # when
            async with aclosing(resolve_any_iterable(public.pending)) as items:
                first_name = (await anext(items)).name
                outside = await current_settings()

            # then
            assert first_name == "prepared"
            assert outside == 0
            assert seen == [7, -7]

    async def test_bulk_stream_keeps_owner_out_of_consumer(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        async with module as public:
            stream = public.records.bulk_create([Record(name="example")])

            # when
            async with aclosing(resolve_any_iterable(stream)) as items:
                first_name = (await anext(items)).name
                outside = await current_settings()

            # then
            assert first_name == "example"
            assert outside == 0
            assert seen == [7, -7]

    @pytest.mark.parametrize("asynchronous", [False, True])
    @pytest.mark.parametrize("error_type", [ValueError, asyncio.CancelledError])
    async def test_bulk_consumer_error_reaches_module_resource(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
        resource_errors: list[BaseException | None],
        error_type: type[BaseException],
        asynchronous: bool,
    ) -> None:
        # given
        module, seen = modular_records
        failure = error_type("consumer stopped")
        input_errors: list[BaseException | None] = []

        def sync_values() -> Generator[Record, None, None]:
            try:
                yield Record(name="example")
                pytest.fail(
                    "A second batch was read after the consumer stopped"
                )
            finally:
                input_errors.append(sys.exception())

        async def values() -> AsyncIterator[Record]:
            try:
                yield Record(name="example")
                pytest.fail(
                    "A second batch was read after the consumer stopped"
                )
            finally:
                input_errors.append(sys.exception())

        # when
        async with module as public:
            public.records.chunk_size = 1
            stream = public.records.bulk_create(
                values() if asynchronous else sync_values()
            )
            async with aclosing(resolve_any_iterable(stream)) as items:
                await anext(items)
                with pytest.raises(error_type) as caught:
                    await items.athrow(failure)

        # then
        assert caught.value is failure
        assert resource_errors == [failure]
        assert input_errors == [failure]
        assert seen == [7, -7]

    async def test_saved_bulk_stream_rejects_closed_module(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        async with module as public:
            stream = public.records.bulk_create([Record(name="example")])

        # when
        with pytest.raises(FastSproutError, match="closed"):
            await stream.to_list()

        # then
        assert seen == []
