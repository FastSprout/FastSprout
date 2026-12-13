"""Synchronous dependencies declared inside an action group."""

from collections.abc import Iterator

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.interfaces.common import Binding, declare_action
from fastsprout.modular import Facade, Module

from .test_group_method_dependency import Settings


class Reader:
    def identify(self, settings: Settings = Depends()) -> tuple[int, str]:
        return id(self), settings.value

    def read(
        self, value: tuple[int, str] = Depends(identify)
    ) -> tuple[int, str]:
        return value


declare_action(Reader, Binding())


def test_local_sync_method_uses_unowned_receiver() -> None:
    # given
    reader = Reader()

    # when
    result = reader.read()

    # then
    assert result == (id(reader), "default")


async def test_local_sync_method_uses_each_owned_receiver() -> None:
    # given
    class Public(Facade):
        first: Reader = Reader()
        second: Reader = Reader()

    # when
    async with Module(Public, Settings(value="owned")) as public:
        first, second = public.first.read(), public.second.read()

        # then
        assert first == (id(public.first), "owned")
        assert second == (id(public.second), "owned")


async def test_local_sync_generator_dependency_closes() -> None:
    # given
    events: list[str] = []

    class Resources:
        def resource(self) -> Iterator[int]:
            events.append("open")
            try:
                yield id(self)
            finally:
                events.append("close")

        def read(self, value: int = Depends(resource)) -> int:
            return value

    declare_action(Resources, Binding())
    group = Resources()

    @action
    async def call() -> int:
        return group.read()

    # when
    result = await call()

    # then
    assert result == id(group)
    assert events == ["open", "close"]


async def test_sync_action_keeps_arguments_from_outer_invocation() -> None:
    # given
    def dependency(key: str) -> str:
        return key

    class Group:
        def read(self, value: str = Depends(dependency)) -> str:
            return value

    declare_action(Group, Binding())
    group = Group()

    @action
    async def outer(key: str) -> str:
        return group.read()

    # when
    result = await outer("shared")

    # then
    assert result == "shared"


def test_local_sync_generator_action_uses_its_receiver() -> None:
    # given
    class Group:
        def identify(self) -> int:
            return id(self)

        def stream(self, value: int = Depends(identify)) -> Iterator[int]:
            yield value

    declare_action(Group, Binding())
    group = Group()

    # when
    result = list(group.stream())

    # then
    assert result == [id(group)]


async def test_sync_action_preserves_outer_dependency_cache() -> None:
    # given
    calls: list[int] = []

    def resource() -> object:
        calls.append(1)
        return object()

    class Group:
        def read(self, value: object = Depends(resource)) -> object:
            return value

    declare_action(Group, Binding())
    group = Group()

    @action
    async def again(value: object = Depends(resource)) -> object:
        return value

    @action
    async def outer(first: object = Depends(resource)) -> bool:
        second = group.read()
        third = await again()
        return first is second is third

    # when
    result = await outer()

    # then
    assert result is True
    assert calls == [1]


async def test_sync_generator_keeps_outer_arguments_during_iteration() -> None:
    # given
    def dependency(key: str) -> str:
        return key

    class Group:
        def read(self, value: str = Depends(dependency)) -> str:
            return value

        def stream(self) -> Iterator[str]:
            yield self.read()

    declare_action(Group, Binding())
    group = Group()

    @action
    async def outer(key: str) -> list[str]:
        return list(group.stream())

    # when
    result = await outer("shared")

    # then
    assert result == ["shared"]


async def test_sync_action_receiver_does_not_leak_into_child_task() -> None:
    # given
    from asyncio import Event, create_task
    from gc import collect
    from weakref import ref

    ready = Event()

    class Group:
        def identify(self) -> int:
            return id(self)

        def launch(self):
            async def delayed() -> int:
                await ready.wait()
                return await lookup()

            return create_task(delayed())

    declare_action(Group, Binding())

    @action
    async def lookup(value: int = Depends(Group.identify)) -> int:
        return value

    group = Group()
    reference = ref(group)
    task = group.launch()

    # when
    del group
    collect()

    # then
    assert reference() is None
    ready.set()
    assert isinstance(await task, int)
