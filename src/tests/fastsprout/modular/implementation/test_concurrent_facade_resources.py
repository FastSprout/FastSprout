"""Concurrent reads cache only resources that opt into reuse."""

import asyncio
from collections.abc import AsyncIterator
from contextvars import ContextVar

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    label: str


@pytest.mark.parametrize("use_cache", [False, True])
async def test_concurrent_facade_resource_acquisition(use_cache: bool) -> None:
    ready = asyncio.Event()
    owner: ContextVar[int] = ContextVar("resource_owner")
    opened: list[tuple[int, str]] = []
    acquired: list[tuple[int, str]] = []
    closed: list[tuple[int, str]] = []
    expected_count = 1 if use_cache else 2

    async def resource(
        settings: Settings = Depends(),
    ) -> AsyncIterator[tuple[int, str]]:
        index = len(opened)
        value = (index, settings.label)
        token = owner.set(index)
        opened.append(value)
        try:
            if len(opened) == expected_count:
                ready.set()
            await ready.wait()
            acquired.append(value)
            yield value
        finally:
            assert owner.get() == index
            owner.reset(token)
            closed.append(value)

    dependency: tuple[int, str] = Depends(resource, use_cache=use_cache)

    class Catalog(Facade):
        @action
        async def read(
            self, value: tuple[int, str] = dependency
        ) -> tuple[int, str]:
            return value

        @action
        async def both(self) -> list[tuple[int, str]]:
            results = await asyncio.gather(self.read(), self.read())
            assert not closed
            return list(results)

    async with Module(Catalog, Settings(label="catalog")) as catalog:
        async with asyncio.timeout(2):
            values = await catalog.both()

    assert values == [(0, "catalog"), (expected_count - 1, "catalog")]
    assert len(opened) == expected_count
    assert closed == list(reversed(acquired))
