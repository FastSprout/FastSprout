from collections.abc import AsyncGenerator, AsyncIterator

import pytest

from fastsprout.actions import DataS, action
from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.types.iterable import resolve_any_iterable
from fastsprout.data import DataR, sql
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite

from ...actions.service.datas.common import Record
from .test_runtime import Adapter


@pytest.mark.parametrize("finish", ["exhaust", "close", "shutdown"])
async def test_datas_stream_outlives_the_action_that_opens_it(
    finish: str,
) -> None:
    sessions: list[DataR] = []

    async def provide_router() -> AsyncIterator[DataR]:
        async with DataR() as router:
            sessions.append(router)
            yield router

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[DataR] = provide_router

    async with TestSQLite(Record):
        reader = Reader(Module(Catalog, configure=configure))
        reader.sessions = sessions
        reader.finish = finish
        await Boot(reader).run()
        assert sessions[0].bindings is None
        if finish == "shutdown":
            with pytest.raises(FastSproutError, match="activation is closed"):
                await anext(reader.stream)


@action
class CatalogActions:
    def __init__(self, records: DataS[Record]) -> None:
        self.records = records

    async def open(self) -> AsyncGenerator[Record, None]:
        stream = resolve_any_iterable(
            self.records.stream(sql.SQLQuery(Record).order_by(Record.name))
        )
        assert (await anext(stream)).name == "Ada"
        return stream


class Catalog(Facade):
    records: DataS[Record]
    actions: CatalogActions

    def __init__(self) -> None:
        self.records = DataS(Record)
        self.actions = CatalogActions(self.records)


class Reader(Adapter):
    stream: AsyncGenerator[Record, None]
    sessions: list[DataR]
    finish: str

    async def __call__(self, host: Hostable) -> None:
        catalog = host.get(Catalog)
        async with DataR() as seed:
            for name in ("Ada", "Grace"):
                await catalog.records.create(Record(name=name), datar=seed)

        self.stream = await catalog.actions.open()
        assert len(self.sessions) == 1
        assert self.sessions[0].bindings is not None
        if self.finish == "exhaust":
            assert [row.name async for row in self.stream] == ["Grace"]
        elif self.finish == "close":
            await self.stream.aclose()
        if self.finish != "shutdown":
            assert self.sessions[0].bindings is None
