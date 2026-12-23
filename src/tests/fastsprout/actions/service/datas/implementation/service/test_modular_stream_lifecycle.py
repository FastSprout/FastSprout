import asyncio
import gc
import weakref
from collections.abc import AsyncIterator
from contextlib import aclosing

import pytest

from fastsprout.actions import DataS
from fastsprout.core import DependencyInjector, Depends
from fastsprout.data.utils.iterable import resolve_any_iterable
from fastsprout.modular import Module

from ...common import Record
from .modular_fixtures import Public, Settings


class WrongStreamTaskError(AssertionError):
    """A task-bound stream resource closed in a different task."""


class TestModularStreamLifecycle:
    async def test_abandoned_stream_releases_resource_in_acquiring_task(
        self, records: DataS[Record]
    ) -> None:
        await records.create(Record(name="example"))
        closed = asyncio.Event()
        tasks: list[asyncio.Task[object] | None] = []

        async def resource() -> AsyncIterator[None]:
            tasks.append(asyncio.current_task())
            try:
                yield
            finally:
                tasks.append(asyncio.current_task())
                closed.set()

        def configure(injector: DependencyInjector) -> None:
            injector.dependency_providers[DataS[Record]] = lambda: DataS(
                Record, dependencies=[Depends(resource)]
            )

        async with Module(
            Public, Settings(value=7), configure=configure
        ) as public:
            items = resolve_any_iterable(
                public.records.stream(Record.name.eq("example"))
            )
            assert (await anext(items)).name == "example"
            reference = weakref.ref(items)
            del items
            gc.collect()
            await asyncio.wait_for(closed.wait(), timeout=1)
            assert reference() is None
            if tasks[0] is not tasks[1]:
                raise WrongStreamTaskError("Resource closed in another task")

    @pytest.mark.parametrize("early", [False, True])
    async def test_stream_closes_resource_in_the_acquiring_task(
        self, records: DataS[Record], early: bool
    ) -> None:
        await records.create(Record(name="example"))
        await records.create(Record(name="example"))

        async def resource() -> AsyncIterator[None]:
            owner = asyncio.current_task()
            try:
                yield
            finally:
                if asyncio.current_task() is not owner:
                    raise WrongStreamTaskError(
                        "Resource closed in another task"
                    )

        def configure(injector: DependencyInjector) -> None:
            injector.dependency_providers[DataS[Record]] = lambda: DataS(
                Record, dependencies=[Depends(resource)]
            )

        async with Module(
            Public, Settings(value=7), configure=configure
        ) as public:
            stream = public.records.stream(Record.name.eq("example"))
            async with aclosing(resolve_any_iterable(stream)) as items:
                names = [(await anext(items)).name]
                if not early:
                    names.extend([record.name async for record in items])
            assert names == ["example"] * (1 if early else 2)
