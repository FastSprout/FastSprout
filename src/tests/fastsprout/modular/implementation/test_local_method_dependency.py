"""Dependencies declared inside the same action group."""

from collections.abc import AsyncIterator
from gc import collect
from weakref import ReferenceType, ref

import pytest

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, Depends
from fastsprout.modular import Facade, Module

from .test_group_method_dependency import Settings


@action
class Reader:
    async def identify(self, settings: Settings = Depends()) -> tuple[int, str]:
        return id(self), settings.value

    async def read(
        self, value: tuple[int, str] = Depends(identify)
    ) -> tuple[int, str]:
        return value


@action
async def read_both(first: Reader, second: Reader) -> list[tuple[int, str]]:
    return [await first.read(), await second.read()]


async def test_local_method_dependency_uses_each_receiver() -> None:
    # given
    class Public(Facade):
        first: Reader = Reader()
        second: Reader = Reader()

    # when
    async with Module(Public, Settings(value="owned")) as public:
        result = await read_both(public.first, public.second)

        # then
        assert result == [
            (id(public.first), "owned"),
            (id(public.second), "owned"),
        ]


async def test_local_method_dependency_preserves_resource_cleanup() -> None:
    # given
    events: list[str] = []

    @action
    class Resources:
        async def resource(self) -> AsyncIterator[int]:
            events.append("open")
            try:
                yield id(self)
            finally:
                events.append("close")

        async def read(self, value: int = Depends(resource)) -> int:
            return value

    class Public(Facade):
        resources: Resources

    # when
    async with Module(Public) as public:
        result = await public.resources.read()

        # then
        assert result == id(public.resources)
        assert events == ["open", "close"]


async def test_local_method_dependency_uses_unowned_receiver() -> None:
    # given
    reader = Reader()

    # when
    result = await reader.read()

    # then
    assert result == (id(reader), "default")


async def test_local_method_dependency_preserves_inherited_receiver() -> None:
    # given
    class Derived(Reader):
        pass

    reader = Derived()

    # when
    result = await reader.read()

    # then
    assert result == (id(reader), "default")


async def test_local_method_dependency_honors_explicit_override() -> None:
    # given
    original = vars(Reader)["identify"].__wrapped__

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_overrides[original] = lambda: (42, "override")

    class Public(Facade):
        reader: Reader

    # when
    async with Module(Public, configure=configure) as public:
        result = await public.reader.read()

    # then
    assert result == (42, "override")


async def test_local_method_invocation_does_not_keep_its_class_alive() -> None:
    # given
    async def create() -> ReferenceType[type[object]]:
        @action
        class Temporary:
            async def value(self) -> int:
                return 1

            async def read(self, value: int = Depends(value)) -> int:
                return value

        assert await Temporary().read() == 1
        return ref(Temporary)

    owner = await create()

    # when
    collect()

    # then
    assert owner() is None


async def test_local_method_dependency_on_explicit_receiver() -> None:
    # given
    reader = Reader()

    # when
    result = await Reader.read(reader)

    # then
    assert result == (id(reader), "default")


async def test_local_decorated_method_as_dependency() -> None:
    # given
    @action
    class Group:
        @action
        async def identify(self) -> int:
            return id(self)

        async def read(self, value: int = Depends(identify)) -> int:
            return value

    group = Group()

    # when
    result = await group.read()

    # then
    assert result == id(group)


async def test_local_dependency_skips_other_group_methods() -> None:
    # given
    @action
    class Group:
        async def unrelated(self) -> int:
            raise AssertionError("Unexpected dependency")

        async def identify(self) -> int:
            return id(self)

        async def read(self, value: int = Depends(identify)) -> int:
            return value

    group = Group()

    # when
    result = await group.read()

    # then
    assert result == id(group)


async def test_original_method_remains_usable_as_independent_provider() -> None:
    # given
    class Other:
        pass

    @action
    class Group(Other):
        async def identify(self: Other = Depends(Other)) -> type:
            return type(self)

    original = vars(Group)["identify"].__wrapped__

    @action
    async def consume(value: type = Depends(original)) -> type:
        return value

    # when
    result = await consume()

    # then
    assert result is Other


async def test_decorated_local_method_resolves_arguments_and_caches() -> None:
    # given
    calls: list[int] = []

    def number() -> int:
        calls.append(1)
        return 7

    @action
    class Group:
        @action
        async def identify(
            self, value: int = Depends(number)
        ) -> tuple[int, int]:
            calls.append(2)
            return id(self), value

        async def read(
            self,
            first: tuple[int, int] = Depends(identify),
            second: tuple[int, int] = Depends(identify),
        ) -> tuple[tuple[int, int], tuple[int, int]]:
            return first, second

    @action
    async def both(first: Group, second: Group):
        return await first.read(), await second.read()

    first, second = Group(), Group()

    # when
    values = await both(first, second)

    # then
    assert values == (
        ((id(first), 7), (id(first), 7)),
        ((id(second), 7), (id(second), 7)),
    )
    assert calls.count(2) == 2


async def test_local_generator_dependency_closes_after_failure() -> None:
    # given
    events: list[str] = []

    @action
    class Resources:
        async def resource(self) -> AsyncIterator[int]:
            try:
                yield 7
            finally:
                events.append("closed")

        async def fail(self, value: int = Depends(resource)) -> None:
            raise ValueError(value)

    # when
    with pytest.raises(ValueError, match="7"):
        await Resources().fail()

    # then
    assert events == ["closed"]
