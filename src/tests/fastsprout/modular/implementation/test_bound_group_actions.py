"""Bound group actions retain their owning module."""

from collections.abc import AsyncGenerator, Awaitable, Callable
from functools import partial, wraps

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
from fastsprout.core.depends.invocation import (
    stream_dependencies,
    sync_dependencies,
)
from fastsprout.core.depends.stream.action import StaticStreamAction
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    label: str = "default"


@action
class LabelsService:
    @action
    async def read(self, settings: Settings = Depends()) -> str:
        return settings.label

    # Exercise the native descriptors before an interface explicitly decorates them.
    # pylint: disable-next=missing-action-decorator
    async def stream(
        self, settings: Settings = Depends()
    ) -> AsyncGenerator[str, None]:
        yield settings.label

    @sync_dependencies
    # pylint: disable=missing-action-decorator
    def read_sync(self, settings: Settings = Depends()) -> str:
        return settings.label


@pytest.mark.parametrize("wrapped", [False, True])
async def test_bound_group_actions_use_and_keep_module_ownership(
    wrapped: bool,
) -> None:
    group = LabelsService()

    class Catalog(Facade):
        read: Callable[[], Awaitable[str]] = group.read
        stream: Callable[[], AsyncGenerator[str, None]] = group.stream

    async with Module(Catalog, Settings(label="catalog")) as catalog:
        read_action = partial(catalog.read) if wrapped else catalog.read
        stream_action = partial(catalog.stream) if wrapped else catalog.stream
        assert await read_action() == "catalog"
        assert [item async for item in stream_action()] == ["catalog"]

        class Other(Facade):
            read: Callable[[], Awaitable[str]] = read_action
            stream: Callable[[], AsyncGenerator[str, None]] = stream_action

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A foreign action was re-exported")

    with pytest.raises(FastSproutError, match="activation is closed"):
        await read_action()


async def test_failed_activation_releases_bound_group_action() -> None:
    first_group, second_group = LabelsService(), LabelsService()

    class Owner(Facade):
        read: Callable[[], Awaitable[str]] = second_group.read

    class Invalid(Facade):
        first: Callable[[], Awaitable[str]] = first_group.read
        second: Callable[[], Awaitable[str]] = second_group.read

    class Recovered(Facade):
        read: Callable[[], Awaitable[str]] = first_group.read

    async with Module(Owner, Settings(label="owner")):
        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Invalid):
                pytest.fail("A foreign action was re-exported")
        async with Module(Recovered, Settings(label="recovered")) as recovered:
            assert await recovered.read() == "recovered"


@pytest.mark.parametrize("wrapped", [False, True])
async def test_bound_stream_owns_its_group(wrapped: bool) -> None:
    group = LabelsService()

    class Catalog(Facade):
        stream: Callable[[], AsyncGenerator[str, None]] = group.stream

    async with Module(Catalog, Settings(label="catalog")) as catalog:
        stream_action = partial(catalog.stream) if wrapped else catalog.stream
        assert [item async for item in stream_action()] == ["catalog"]

        class Other(Facade):
            stream: Callable[[], AsyncGenerator[str, None]] = stream_action

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A foreign stream was re-exported")

    with pytest.raises(FastSproutError, match="activation is closed"):
        _ = [item async for item in stream_action()]


@pytest.mark.parametrize("wrapped", [False, True])
async def test_bound_sync_action_owns_its_group(wrapped: bool) -> None:
    group = LabelsService()

    class Catalog(Facade):
        read: Callable[[], str] = group.read_sync

    async with Module(Catalog, Settings(label="catalog")) as catalog:
        read_action = partial(catalog.read) if wrapped else catalog.read
        assert read_action() == "catalog"

        class Other(Facade):
            read: Callable[[], str] = read_action

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A foreign action was re-exported")

    with pytest.raises(FastSproutError, match="activation is closed"):
        read_action()


async def test_wrapped_group_action_keeps_ownership() -> None:
    group = LabelsService()
    original = group.read

    @action
    @wraps(original)
    async def wrapped(*args: object, **kwargs: object) -> str:
        return await original()

    class Catalog(Facade):
        read: Callable[[], Awaitable[str]] = wrapped

    async with Module(Catalog, Settings(label="catalog")) as catalog:
        assert await catalog.read() == "catalog"

        class Other(Facade):
            read: Callable[[], Awaitable[str]] = wrapped

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A wrapped foreign action was re-exported")


async def test_group_data_is_not_inspected_as_an_action() -> None:
    class Data:
        @property
        def binding_owner(self) -> object:
            pytest.fail("Ordinary data was inspected as an action")

        @property
        def __wrapped__(self) -> object:
            pytest.fail("Ordinary data was inspected as a wrapper")

    @action
    class GroupService:
        def __init__(self) -> None:
            self.data = Data()

        @action
        async def read(self) -> str:
            return "ok"

    group = GroupService()

    class Catalog(Facade):
        read: Callable[[], Awaitable[str]] = group.read

    async with Module(Catalog) as catalog:
        assert await catalog.read() == "ok"


async def test_unannotated_stream_descriptor_rejects_foreign_owner() -> None:
    @stream_dependencies
    async def values() -> AsyncGenerator[str, None]:
        yield "owned"

    class Source(Facade):
        rows = StaticStreamAction(values)

    async with Module(Source) as source:

        class Other(Facade):
            rows = StaticStreamAction(source.rows)

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A foreign stream was re-exported")
