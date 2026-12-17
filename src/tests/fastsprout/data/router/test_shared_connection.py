import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from fastsprout.data.backend.sql import SQLSignpost
from fastsprout.data.exceptions import NoSessionError
from fastsprout.data.router import DataR
from fastsprout.data.router.exceptions import DataRError

from .conftest import ItemEntity


@pytest.mark.parametrize(
    ("close_while_opening", "error"),
    [
        (False, None),
        (True, None),
        (True, RuntimeError("another connection failed")),
        (True, asyncio.CancelledError("module stopped")),
    ],
)
async def test_shared_connection_acquisition(
    close_while_opening: bool,
    error: BaseException | None,
    signpost: SQLSignpost,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    router = DataR()
    await router.__aenter__()
    opening = asyncio.Event()
    release = asyncio.Event()
    second_started = asyncio.Event()
    opened: list[object] = []
    closed: list[object] = []
    cleanup_errors: list[BaseException | None] = []

    original = signpost.factory

    @asynccontextmanager
    async def factory() -> AsyncIterator[AsyncSession]:
        async with original() as connection:
            opened.append(connection)
            opening.set()
            await release.wait()
            try:
                yield connection
            finally:
                closed.append(connection)
                cleanup_errors.append(sys.exception())

    monkeypatch.setattr(signpost, "factory", factory)
    shared = router.__init_bindings__.add(ItemEntity).factory

    async def acquire() -> object:
        async with shared() as connection:
            return connection

    async def acquire_second() -> object:
        second_started.set()
        return await acquire()

    # when
    async with asyncio.timeout(2):
        first = asyncio.create_task(acquire())
        await opening.wait()
        second = asyncio.create_task(acquire_second())
        await second_started.wait()
        if close_while_opening:
            await router.__aexit__(type(error) if error else None, error, None)
        release.set()
        results = await asyncio.gather(first, second, return_exceptions=True)
        await router.__aexit__(None, None, None)

    # then
    assert len(opened) == 1
    assert closed == opened
    assert len(cleanup_errors) == 1
    assert cleanup_errors[0] is error
    assert (
        list(map(type, results)) == [NoSessionError, NoSessionError]
        if close_while_opening
        else results == opened * 2
    )


async def test_router_reentry_preserves_active_bindings() -> None:
    router = DataR()
    async with router:
        bindings = router.__init_bindings__
        with pytest.raises(DataRError, match="already active or closing"):
            await router.__aenter__()
        assert router.__init_bindings__ is bindings


async def test_router_rejects_reentry_until_connections_close() -> None:
    # given
    router = DataR()
    closing, release = asyncio.Event(), asyncio.Event()

    @asynccontextmanager
    async def factory() -> AsyncIterator[int]:
        try:
            yield 1
        finally:
            closing.set()
            await release.wait()

    # when
    await router.__aenter__()
    bindings = router.__init_bindings__
    async with bindings.shared_factory(1, factory)() as value:
        assert value == 1
    async with asyncio.timeout(2):
        task = asyncio.create_task(router.__aexit__(None, None, None))
        try:
            await closing.wait()
            with pytest.raises(DataRError, match="already active or closing"):
                await router.__aenter__()
        finally:
            release.set()
            await task

    # then
    assert not bindings.opened
    async with router:
        assert router.__init_bindings__ is not bindings
