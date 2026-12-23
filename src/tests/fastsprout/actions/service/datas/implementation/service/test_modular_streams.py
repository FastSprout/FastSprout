import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing

import pytest

from fastsprout.actions import DataS
from fastsprout.core import (
    FastSproutError,
)
from fastsprout.data import DataR, sql
from fastsprout.data.streams.implementation import SimpleAsyncEntityStream
from fastsprout.data.utils.iterable import achain, resolve_any_iterable
from fastsprout.modular import Facade, Module

from ...common import Record
from .modular_fixtures import Public, Settings, current_settings
from .modular_fixtures import modular_records as modular_records
from .modular_fixtures import resource_errors as resource_errors


class TestModularStreams:
    @pytest.mark.parametrize(
        "error_type", [None, ValueError, asyncio.CancelledError]
    )
    async def test_concatenated_stream_closes_active_module_source(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
        resource_errors: list[BaseException | None],
        error_type: type[BaseException] | None,
    ) -> None:
        # given
        await records.create(Record(name="example"))
        module, seen = modular_records
        failure = error_type("consumer stopped") if error_type else None

        async def unconsumed_source() -> AsyncIterator[Record]:
            pytest.fail("The next stream was opened")
            yield Record(name="unexpected")

        # when
        async with module as public:
            stream = public.records.stream(Record.name.eq("example"))
            async with aclosing(achain(stream, unconsumed_source())) as items:
                assert (await anext(items)).name == "example"
                if failure is not None:
                    with pytest.raises(type(failure)) as caught:
                        await items.athrow(failure)
                    assert caught.value is failure

        # then
        assert seen == [7, -7]
        if failure is not None:
            assert resource_errors == [failure]

    @pytest.mark.parametrize("as_values", [False, True])
    @pytest.mark.parametrize(
        "failure",
        [
            ValueError("consumer stopped"),
            asyncio.CancelledError("consumer stopped"),
            BaseExceptionGroup(
                "consumer stopped",
                [ValueError("failed"), asyncio.CancelledError()],
            ),
        ],
    )
    async def test_stream_transform_forwards_consumer_error(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
        resource_errors: list[BaseException | None],
        as_values: bool,
        failure: BaseException,
    ) -> None:
        # given
        await records.create(Record(name="example"))
        module, seen = modular_records

        # when
        async with module as public:
            stream = SimpleAsyncEntityStream(
                public.records.stream(Record.name.eq("example"))
            )
            transformed = (
                stream.to_values(lambda row: row.name).map(str.upper).take(2)
                if as_values
                else stream.map(lambda row: Record(name=row.name)).take(2)
            )
            async with aclosing(resolve_any_iterable(transformed)) as items:
                await anext(items)
                with pytest.raises(type(failure)) as caught:
                    await items.athrow(failure)

        # then
        assert caught.value is failure
        assert resource_errors == [failure]
        assert seen == [7, -7]

    @pytest.mark.parametrize("as_values", [False, True])
    async def test_stream_transform_closes_module_source(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
        as_values: bool,
    ) -> None:
        await records.create(Record(name="example"))
        module, seen = modular_records

        async with module as public:
            stream = SimpleAsyncEntityStream(
                public.records.stream(Record.name.eq("example"))
            )
            if as_values:
                assert await stream.to_values(lambda row: row.name).take(
                    1
                ).to_list() == ["example"]
            else:
                first = await stream.map(
                    lambda row: Record(name=row.name)
                ).first()
                assert first is not None
                assert first.name == "example"

            assert seen == [7, -7]

    async def test_data_service_cannot_be_reexported_by_another_module(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        async with module as public:

            class Consumer(Facade):
                forwarded: DataS[Record] = public.records

            # when
            with pytest.raises(FastSproutError, match="already owned"):
                async with Module(Consumer):
                    pytest.fail("A data service was re-exported")

        # then
        assert seen == []

    async def test_concurrent_modules_keep_stream_settings_separate(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        await records.create(Record(name="example"))

        async def consume(value: int) -> str:
            async with Module(
                Public, Settings(value=value), configure=module.configure
            ) as public:
                stream = public.records.stream(Record.name.eq("example"))
                async with aclosing(resolve_any_iterable(stream)) as items:
                    return (await anext(items)).name

        # when
        results = await asyncio.gather(consume(7), consume(11))

        # then
        assert results == ["example", "example"]
        assert sorted(seen) == [-11, -7, 7, 11]

    async def test_stream_uses_owner_without_leaking_to_consumer(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        async with module as public:
            await public.records.create(Record(name="example"))
            stream = public.records.stream(Record.name.eq("example"))

            # when
            async with aclosing(resolve_any_iterable(stream)) as items:
                first_name = (await anext(items)).name
                outside = await current_settings()

            # then
            assert first_name == "example"
            assert outside == 0
            assert seen == [7, -7, 7, -7]

    async def test_saved_stream_rejects_consumption_after_module_close(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        async with module as public:
            pending = public.records.stream(Record.name.eq("example")).to_list()

        # when
        with pytest.raises(FastSproutError, match="closed"):
            await pending

        # then
        assert seen == []

    async def test_cancelled_stream_closes_dependency_in_module_scope(
        self,
        resource_errors: list[BaseException | None],
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        await records.create(Record(name="example"))
        started = asyncio.Event()

        async def mapper(record: Record) -> Record:
            started.set()
            await asyncio.Event().wait()
            return record

        async with module as public, DataR() as datar:
            stream = public.records.map(
                sql.SQLQuery(Record), mapper, datar=datar
            )
            task = asyncio.create_task(anext(stream))
            try:
                await asyncio.wait_for(started.wait(), timeout=3)

                # when
                task.cancel()
                with pytest.raises(asyncio.CancelledError) as error:
                    await task
            finally:
                if not task.done():
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task

            # then
            assert seen == [7, -7]
            assert resource_errors == [error.value]

    async def test_mapper_failure_reaches_dependency_in_module_scope(
        self,
        resource_errors: list[BaseException | None],
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        await records.create(Record(name="example"))

        failure = ValueError("invalid example")

        async def mapper(record: Record) -> Record:
            assert record.name == "example"
            raise failure

        async with module as public, DataR() as datar:
            stream = public.records.map(
                sql.SQLQuery(Record), mapper, datar=datar
            )

            # when
            with pytest.raises(ValueError, match="invalid example") as error:
                await anext(stream)

            # then
            assert error.value is failure
            assert seen == [7, -7]
            assert resource_errors == [failure]
