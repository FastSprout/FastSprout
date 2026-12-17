"""Synchronous dependencies between public action groups."""

from collections.abc import Callable
from functools import wraps
from gc import collect
from inspect import Signature
from weakref import ReferenceType, ref

import pytest

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.interfaces.common import Binding, declare_action
from fastsprout.modular import Facade, Module

from .test_group_method_dependency import Settings


class SyncReader:
    def read(self, settings: Settings = Depends()) -> tuple[int, str]:
        return id(self), settings.value


declare_action(SyncReader, Binding())


@action
class SyncConsumerService:
    @action
    async def read(
        self, result: tuple[int, str] = Depends(SyncReader.read)
    ) -> tuple[int, str]:
        return result


async def test_sync_method_dependency_from_another_group() -> None:
    # given
    class PublicConsumer(Facade):
        reader: SyncReader
        consumer: SyncConsumerService

    # when
    async with Module(PublicConsumer, Settings(value="owned")) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(public.reader), "owned")
        assert public.reader.read() == actual
        assert SyncReader.read(public.reader) == actual


async def test_sync_method_dependency_from_sync_group() -> None:
    # given
    class DirectConsumer:
        def read(
            self, result: tuple[int, str] = Depends(SyncReader.read)
        ) -> tuple[int, str]:
            return result

    declare_action(DirectConsumer, Binding())

    class PublicConsumer(Facade):
        reader: SyncReader
        consumer: DirectConsumer

    # when
    async with Module(PublicConsumer, Settings(value="owned")) as public:
        actual = public.consumer.read()

        # then
        assert actual == (id(public.reader), "owned")


async def test_sync_method_dependency_reuses_invocation_cache() -> None:
    # given
    @action
    class DoubleConsumerService:
        @action
        async def read(
            self,
            first: tuple[int, str] = Depends(SyncReader.read),
            second: tuple[int, str] = Depends(SyncReader.read),
        ) -> bool:
            return first is second

    class PublicConsumer(Facade):
        reader: SyncReader
        consumer: DoubleConsumerService

    # when
    async with Module(PublicConsumer) as public:
        actual = await public.consumer.read()

        # then
        assert actual is True


async def test_sync_method_dependency_preserves_declaring_group_on_inheritance() -> (
    None
):
    # given
    class DerivedReader(SyncReader):
        pass

    declare_action(DerivedReader, Binding())

    class PublicConsumer(Facade):
        reader: SyncReader
        consumer: SyncConsumerService

    # when
    async with Module(PublicConsumer, Settings(value="owned")) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(public.reader), "owned")


async def test_sync_method_dependency_rejects_multiple_groups() -> None:
    # given
    class PublicConsumer(Facade):
        first: SyncReader = SyncReader()
        second: SyncReader = SyncReader()
        consumer: SyncConsumerService

    # when
    async with Module(PublicConsumer) as public:
        # then
        with pytest.raises(FastSproutError, match=r"multiple.*SyncReader"):
            await public.consumer.read()


@pytest.mark.parametrize(
    "registry", ["dependency_providers", "dependency_overrides"]
)
async def test_sync_method_dependency_honors_a_provider(registry: str) -> None:
    # given
    replacement = SyncReader()

    class PublicConsumer(Facade):
        first: SyncReader = SyncReader()
        second: SyncReader = SyncReader()
        consumer: SyncConsumerService

    def configure(injector: DependencyInjector) -> None:
        getattr(injector, registry)[SyncReader] = lambda: replacement

    # when
    async with Module(PublicConsumer, configure=configure) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(replacement), "default")


async def test_sync_method_metadata_does_not_replace_another_function() -> None:
    # given
    @wraps(SyncReader.read)
    def alternate() -> tuple[int, str]:
        return (42, "alternate")

    vars(alternate)["__signature__"] = Signature()

    @action
    class ConsumerWithAlternateService:
        @action
        async def read(
            self, result: tuple[int, str] = Depends(alternate)
        ) -> tuple[int, str]:
            return result

    class PublicConsumer(Facade):
        reader: SyncReader
        consumer: ConsumerWithAlternateService

    # when
    async with Module(PublicConsumer) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (42, "alternate")


def test_sync_method_reference_does_not_keep_its_class_alive() -> None:
    # given
    def create() -> tuple[ReferenceType[type[object]], Callable[..., int]]:
        def read(self: object) -> int:
            return 1

        class Reader:
            action = read

        declare_action(Reader, Binding())
        return ref(Reader), Reader.action

    owner, method = create()

    # when
    collect()

    # then
    assert owner() is None
    assert method.__name__ == "read"
    with pytest.raises(
        FastSproutError, match="declaring group no longer exists"
    ):
        DependencyInjector().resolve(Depends(method), int)
