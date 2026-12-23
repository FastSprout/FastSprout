import asyncio
import sys
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator
from contextlib import aclosing, suppress

import pytest

from fastsprout.actions import DataS
from fastsprout.boot.implementation import Boot, ModuleSelection
from fastsprout.boot.protocols import Hostable
from fastsprout.core import FastSproutError
from fastsprout.data import DataR, sql
from fastsprout.data.capabilities import BaseQuery
from fastsprout.data.entity import Entitieable
from fastsprout.data.streams.implementation import (
    JoinedStream,
    SimpleAsyncEntityStream,
)
from fastsprout.data.utils.iterable import resolve_any_iterable
from fastsprout.modular import Module

from ...common import Record
from .modular_fixtures import (
    Public,
    Settings,
    current_settings,
)
from .modular_fixtures import modular_records as modular_records
from .modular_fixtures import resource_errors as resource_errors


def select_rows(
    service: DataS[Record], datar: DataR, operation: str
) -> AsyncIterable[Record | tuple[Record, Record]]:
    query = sql.SQLQuery(Record)
    if operation == "map":
        return service.map(query, lambda row: row, datar=datar)
    if operation == "join":
        return service.join(
            query, query, on=(Record.id, Record.id), datar=datar
        )
    return service.stream(query, datar=datar)


class TestModularBoot:
    @pytest.mark.parametrize(
        "failure_type", [None, ValueError, asyncio.CancelledError]
    )
    async def test_shutdown_closes_suspended_stream(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
        resource_errors: list[BaseException | None],
        failure_type: type[BaseException] | None,
    ) -> None:
        # given
        await records.create(Record(name="example"))
        module, seen = modular_records
        failure = failure_type("adapter failed") if failure_type else None

        class Adapter(ModuleSelection):
            rows: AsyncGenerator[Record, None]

            async def __call__(self, host: Hostable) -> None:
                service = host.get(Public).records
                stream = service.stream(sql.SQLQuery(Record))
                self.rows = resolve_any_iterable(stream)
                await anext(self.rows)
                if failure is not None:
                    raise failure

        adapter = Adapter()
        adapter.include(module)
        expected: BaseException | None = None

        try:
            # when
            if failure is None:
                await Boot(adapter).run()
            else:
                with pytest.raises(
                    asyncio.CancelledError
                    if isinstance(failure, asyncio.CancelledError)
                    else ExceptionGroup
                ) as caught:
                    await Boot(adapter).run()
                expected = caught.value

            # then
            assert seen == [7, -7]
            if expected is None:
                assert len(resource_errors) == 1
                assert isinstance(resource_errors[0], GeneratorExit)
            else:
                assert resource_errors == [expected]
            with pytest.raises(FastSproutError, match="activation is closed"):
                await anext(adapter.rows)
        finally:
            with suppress(FastSproutError):
                await adapter.rows.aclose()

    @pytest.mark.parametrize("operation", ["stream", "map", "join"])
    @pytest.mark.parametrize("error_type", [ValueError, asyncio.CancelledError])
    async def test_query_source_receives_consumer_error(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
        monkeypatch: pytest.MonkeyPatch,
        operation: str,
        error_type: type[BaseException],
    ) -> None:
        # given
        await records.create(Record(name="example"))
        original = DataR.stream
        received: list[tuple[BaseException | None, int]] = []
        failure = error_type("consumer stopped")

        def observe[E: Entitieable, Statement](
            router: DataR, query: BaseQuery[E, Statement]
        ) -> SimpleAsyncEntityStream[E]:
            async def rows() -> AsyncIterator[E]:
                try:
                    async with aclosing(
                        resolve_any_iterable(original(router, query))
                    ) as source:
                        async for row in source:
                            yield row
                finally:
                    received.append((sys.exception(), await current_settings()))

            return SimpleAsyncEntityStream(rows())

        monkeypatch.setattr(DataR, "stream", observe)
        module, seen = modular_records

        class Adapter(ModuleSelection):
            async def __call__(self, host: Hostable) -> None:
                service = host.get(Public).records
                async with DataR() as datar:
                    stream = select_rows(service, datar, operation)
                    async with aclosing(resolve_any_iterable(stream)) as rows:
                        row = await anext(rows)
                        assert (
                            row[0] if isinstance(row, tuple) else row
                        ).name == "example"
                        with pytest.raises(error_type) as caught:
                            await rows.athrow(failure)
                        assert caught.value is failure
                assert await current_settings() == 0

        adapter = Adapter()
        adapter.include(module)

        # when
        await Boot(adapter).run()

        # then
        assert received == (
            [(None, 7), (failure, 7)] if operation == "join" else [(failure, 7)]
        )
        assert seen == [7, -7]

    async def test_independent_boots_isolate_data_service_streams(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
    ) -> None:
        # given
        module, seen = modular_records
        await records.create(Record(name="example"))

        class Adapter(ModuleSelection):
            def __init__(self) -> None:
                super().__init__()
                self.names: list[str] = []
                self.mapped: list[str] = []
                self.outside = -1

            async def __call__(self, host: Hostable) -> None:
                stream = host.get(Public).records.stream(
                    Record.name.eq("example")
                )
                async with aclosing(resolve_any_iterable(stream)) as items:
                    self.names.append((await anext(items)).name)
                    self.outside = await current_settings()

                async def mapper(record: Record) -> Record:
                    value = await current_settings()
                    return Record(name=f"{record.name}:{value}")

                async with DataR() as datar:
                    mapped = host.get(Public).records.map(
                        sql.SQLQuery(Record), mapper, datar=datar
                    )
                    async with aclosing(mapped) as items:
                        self.mapped.append((await anext(items)).name)

        first, second = Adapter(), Adapter()
        first.include(
            Module(Public, Settings(value=7), configure=module.configure)
        )
        second.include(
            Module(Public, Settings(value=11), configure=module.configure)
        )

        # when
        await asyncio.gather(Boot(first).run(), Boot(second).run())

        # then
        assert first.names == second.names == ["example"]
        assert first.mapped == ["example:7"]
        assert second.mapped == ["example:11"]
        assert first.outside == second.outside == 0
        assert sorted(seen) == [-11, -11, -7, -7, 7, 7, 11, 11]

    @pytest.mark.parametrize(
        "error_type", [None, ValueError, asyncio.CancelledError]
    )
    async def test_join_closes_each_source_with_its_module_settings(
        self,
        records: DataS[Record],
        modular_records: tuple[Module[Public, Settings], list[int]],
        resource_errors: list[BaseException | None],
        error_type: type[BaseException] | None,
    ) -> None:
        module, seen = modular_records
        await records.create(Record(name="example"))

        class Other(Public):
            pass

        class Adapter(ModuleSelection):
            async def __call__(self, host: Hostable) -> None:
                async with DataR() as datar:
                    query = Record.name.eq("example")
                    left = host.get(Public).records.stream(query, datar=datar)
                    right = host.get(Other).records.stream(query, datar=datar)
                    names = SimpleAsyncEntityStream(right).to_values(
                        lambda row: row.name
                    )
                    stream = JoinedStream(left).join(
                        names, on=(lambda row: row[0].name, str)
                    )

                    async with aclosing(aiter(stream)) as rows:
                        record, name = await anext(rows)
                        assert record.name == name == "example"
                        assert seen == [11, -11, 7]
                        if error_type is not None:
                            failure = error_type("consumer stopped")
                            with pytest.raises(error_type) as error:
                                await rows.athrow(failure)
                            assert error.value is failure
                            assert resource_errors[1] is failure

                    assert seen == [11, -11, 7, -7]
                    assert resource_errors[0] is None
                    assert await current_settings() == 0

        adapter = Adapter()
        adapter.include(
            module,
            Module(Other, Settings(value=11), configure=module.configure),
        )
        await Boot(adapter).run()
