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
    owner: ContextVar[int] = ContextVar("resource_owner")
    opened: list[tuple[int, str]] = []
    closed: list[tuple[int, str]] = []
    expected_count = 2 if use_cache else 4

    async def resource(
        settings: Settings = Depends(),
    ) -> AsyncIterator[tuple[int, str]]:
        index = len(opened)
        value = (index, settings.label)
        token = owner.set(index)
        opened.append(value)
        try:
            await asyncio.sleep(0)
            yield value
        finally:
            assert owner.get() == index
            owner.reset(token)
            closed.append(value)

    lease: tuple[int, str] = Depends(resource, use_cache=use_cache)

    async def provide(value: tuple[int, str] = lease) -> tuple[int, str]:
        return value

    dependency: tuple[int, str] = Depends(provide, use_cache=use_cache)

    @action
    class CatalogActionsService:
        @action
        async def read(
            self,
            first: tuple[int, str] = dependency,
            second: tuple[int, str] = lease,
        ) -> tuple[tuple[int, str], tuple[int, str]]:
            assert first not in closed and second not in closed
            assert (first == second) is use_cache
            return first, second

        @action
        async def both(self) -> list[tuple[tuple[int, str], tuple[int, str]]]:
            results = await asyncio.gather(self.read(), self.read())
            assert sorted(closed) == opened
            return list(results)

    class Catalog(Facade):
        actions: CatalogActionsService

    async with Module(Catalog, Settings(label="catalog")) as catalog:
        async with asyncio.timeout(2):
            values = await catalog.actions.both()

    assert {first for first, _ in values} == {(0, "catalog"), (1, "catalog")}
    assert len(opened) == expected_count
