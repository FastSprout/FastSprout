"""Interface metadata on native actions."""

from collections.abc import AsyncIterator, Generator
from functools import wraps
from types import ModuleType
from typing import Protocol

from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.interfaces.common import (
    Binding,
    Operation,
    bindings,
    declare,
    declare_action,
    operation,
)
from fastsprout.interfaces.common.declaration import OperationBinding
from fastsprout.modular import Facade, Module


class SyncGroupable(Protocol):
    def inherited(self) -> str: ...

    def overridden(self) -> str: ...

    def sync_static(self) -> str: ...

    def sync_static_stream(self) -> Generator[str, None, None]: ...

    async def async_static(self) -> str: ...

    async def async_static_outer(self) -> str: ...

    async def async_class(self) -> str: ...

    async def async_class_outer(self) -> str: ...

    def sync_class(self) -> str: ...

    def sync_class_outer(self) -> str: ...

    def sync_class_stream(self) -> Generator[str, None, None]: ...

    def sync_class_stream_outer(self) -> Generator[str, None, None]: ...

    def async_class_stream(self) -> AsyncIterator[str]: ...

    def async_class_stream_outer(self) -> AsyncIterator[str]: ...

    def prepared_class_stream(self) -> AsyncIterator[str]: ...

    def sync_stream(self) -> Generator[str, None, None]: ...

    def async_stream(self) -> AsyncIterator[str]: ...

    def async_static_stream(self) -> AsyncIterator[str]: ...

    def async_static_stream_outer(self) -> AsyncIterator[str]: ...


async def test_operation_describes_a_native_action() -> None:
    # given
    @operation(Operation.QUERY)
    @action
    async def find(value: int) -> int:
        return value

    # when
    result = await find(7)
    metadata = list(bindings(find))

    # then
    assert result == 7
    assert len(metadata) == 1
    assert isinstance(metadata[0], OperationBinding)
    assert metadata[0].value == Operation.QUERY


async def test_operation_describes_a_group() -> None:
    # given
    @operation(Operation.QUERY)
    @action
    class Group:
        async def find(self) -> int:
            return 7

    # when
    result = await Group().find()
    metadata = list(bindings(Group))

    # then
    assert result == 7
    assert len(metadata) == 1
    assert isinstance(metadata[0], OperationBinding)
    assert metadata[0].value == Operation.QUERY


async def test_declaring_an_async_function_creates_an_action() -> None:
    # given
    def provide() -> int:
        return 7

    async def find(value: int = Depends(provide)) -> int:
        return value

    binding = Binding()

    # when
    declared = declare_action(find, binding)
    result = await declared()

    # then
    assert result == 7
    assert list(bindings(declared)) == [binding]


async def test_declaring_an_existing_action_keeps_it() -> None:
    # given
    @action
    async def find() -> int:
        return 7

    binding = Binding()

    # when
    declared = declare_action(find, binding)

    # then
    assert declared is find
    assert list(bindings(declared)) == [binding]


async def test_declaring_a_group_wraps_its_async_methods() -> None:
    # given
    def provide() -> int:
        return 7

    class Group:
        async def find(self, value: int = Depends(provide)) -> int:
            return value

    binding = Binding()

    # when
    declared = declare_action(Group, binding)
    result = await declared().find()

    # then
    assert declared is Group
    assert result == 7
    assert list(bindings(declared)) == [binding]


def test_declaring_an_existing_group_preserves_its_actions() -> None:
    # given
    @action
    class Group:
        async def find(self) -> int:
            return 7

    original = vars(Group)["find"]
    binding = Binding()

    # when
    declared = declare_action(Group, binding)

    # then
    assert declared is Group
    assert vars(declared)["find"] is original
    assert list(bindings(declared)) == [binding]


def test_declaring_a_sync_function_resolves_dependencies() -> None:
    # given
    def provide() -> int:
        return 7

    def find(value: int = Depends(provide)) -> int:
        return value

    binding = Binding()

    # when
    declared = declare_action(find, binding)
    result = declared()

    # then
    assert result == 7
    assert list(bindings(declared)) == [binding]


def test_declaring_an_existing_sync_action_keeps_it() -> None:
    # given
    def find() -> int:
        return 7

    first = Binding()
    second = Binding()
    declared = declare_action(find, first)

    # when
    redeclared = declare_action(declared, second)

    # then
    assert redeclared is declared
    assert list(bindings(redeclared)) == [second, first]


async def test_declaring_an_async_generator_resolves_dependencies() -> None:
    # given
    def provide() -> int:
        return 7

    async def values(value: int = Depends(provide)) -> AsyncIterator[int]:
        yield value

    binding = Binding()

    # when
    declared = declare_action(values, binding)
    result = [value async for value in declared()]

    # then
    assert result == [7]
    assert list(bindings(declared)) == [binding]


def test_declaring_an_existing_async_generator_keeps_it() -> None:
    # given
    async def values() -> AsyncIterator[int]:
        yield 7

    first = Binding()
    second = Binding()
    declared = declare_action(values, first)

    # when
    redeclared = declare_action(declared, second)

    # then
    assert redeclared is declared
    assert list(bindings(redeclared)) == [second, first]


def test_declaring_a_sync_generator_resolves_dependencies() -> None:
    # given
    def provide() -> int:
        return 7

    def values(value: int = Depends(provide)) -> Generator[int, None, None]:
        yield value

    binding = Binding()

    # when
    declared = declare_action(values, binding)
    result = list(declared())

    # then
    assert result == [7]
    assert list(bindings(declared)) == [binding]


def test_declaring_an_existing_sync_generator_keeps_it() -> None:
    # given
    def values() -> Generator[int, None, None]:
        yield 7

    first = Binding()
    second = Binding()
    declared = declare_action(values, first)

    # when
    redeclared = declare_action(declared, second)

    # then
    assert redeclared is declared
    assert list(bindings(redeclared)) == [second, first]


async def test_declared_sync_group_uses_its_module_settings() -> None:
    # given
    class Settings(BaseSettings):
        label: str = "default"

    prepared_binding = Binding()

    def mark[T](target: T) -> T:
        return declare_action(target, prepared_binding)

    namespace = ModuleType("sync_group_example")
    namespace.__dict__.update(
        Depends=Depends,
        Settings=Settings,
        operation=operation,
        Operation=Operation,
        mark=mark,
    )
    exec(
        "def inherited(this, settings: Settings = Depends()):\n"
        "    return settings.label\n"
        "class Base:\n"
        "    inherited = inherited\n"
        "    def overridden(self, settings: Settings = Depends()):\n"
        "        return 'base ' + settings.label\n"
        "    @operation(Operation.QUERY)\n"
        "    @staticmethod\n"
        "    def sync_static(settings: Settings = Depends()):\n"
        "        return settings.label\n"
        "    @staticmethod\n"
        "    def sync_static_stream(settings: Settings = Depends()):\n"
        "        yield settings.label\n"
        "    @staticmethod\n"
        "    @operation(Operation.QUERY)\n"
        "    async def async_static(settings: Settings = Depends()):\n"
        "        return settings.label\n"
        "    @operation(Operation.QUERY)\n"
        "    @staticmethod\n"
        "    async def async_static_outer(settings: Settings = Depends()):\n"
        "        return settings.label\n"
        "    @classmethod\n"
        "    @operation(Operation.QUERY)\n"
        "    @operation(Operation.QUERY)\n"
        "    async def async_class(cls, settings: Settings = Depends()):\n"
        "        return cls.__name__ + ':' + settings.label\n"
        "    @operation(Operation.QUERY)\n"
        "    @classmethod\n"
        "    async def async_class_outer(cls, settings: Settings = Depends()):\n"
        "        return cls.__name__ + ':' + settings.label\n"
        "    @classmethod\n"
        "    @operation(Operation.QUERY)\n"
        "    @operation(Operation.QUERY)\n"
        "    def sync_class(cls, settings: Settings = Depends()):\n"
        "        return cls.__name__ + ':' + settings.label\n"
        "    @operation(Operation.QUERY)\n"
        "    @classmethod\n"
        "    def sync_class_outer(cls, settings: Settings = Depends()):\n"
        "        return cls.__name__ + ':' + settings.label\n"
        "    @classmethod\n"
        "    @operation(Operation.QUERY)\n"
        "    @operation(Operation.QUERY)\n"
        "    def sync_class_stream(cls, settings: Settings = Depends()):\n"
        "        yield cls.__name__ + ':' + settings.label\n"
        "    @operation(Operation.QUERY)\n"
        "    @classmethod\n"
        "    def sync_class_stream_outer(cls, settings: Settings = Depends()):\n"
        "        yield cls.__name__ + ':' + settings.label\n"
        "    @classmethod\n"
        "    @operation(Operation.QUERY)\n"
        "    @operation(Operation.QUERY)\n"
        "    async def async_class_stream(cls, settings: Settings = Depends()):\n"
        "        yield cls.__name__ + ':' + settings.label\n"
        "    @operation(Operation.QUERY)\n"
        "    @classmethod\n"
        "    @operation(Operation.QUERY)\n"
        "    async def async_class_stream_outer(cls, settings: Settings = Depends()):\n"
        "        yield cls.__name__ + ':' + settings.label\n"
        "    @classmethod\n"
        "    @mark\n"
        "    async def prepared_class_stream(cls, settings: Settings = Depends()):\n"
        "        yield cls.__name__ + ':' + settings.label\n"
        "    @staticmethod\n"
        "    @operation(Operation.QUERY)\n"
        "    @operation(Operation.QUERY)\n"
        "    async def async_static_stream(settings: Settings = Depends()):\n"
        "        yield settings.label\n"
        "    @operation(Operation.QUERY)\n"
        "    @staticmethod\n"
        "    async def async_static_stream_outer(settings: Settings = Depends()):\n"
        "        yield settings.label\n"
        "class Group(Base):\n"
        "    def overridden(self, settings: Settings = Depends()):\n"
        "        return 'group ' + settings.label\n"
        "    def sync_stream(this, settings: Settings = Depends()):\n"
        "        yield settings.label\n"
        "    async def async_stream(this, settings: Settings = Depends()):\n"
        "        yield settings.label\n",
        namespace.__dict__,
    )
    group_type = declare_action(namespace.Group, Binding())

    class Catalog(Facade):
        group: SyncGroupable

        def __init__(self) -> None:
            self.group = group_type()

    # when
    async with Module(Catalog, Settings(label="catalog")) as catalog:
        inherited = catalog.group.inherited()
        overridden = catalog.group.overridden()
        static = catalog.group.sync_static()
        static_values = list(catalog.group.sync_static_stream())
        async_static_value = await catalog.group.async_static()
        async_static_outer_value = await catalog.group.async_static_outer()
        async_class_value = await catalog.group.async_class()
        async_class_outer_value = await catalog.group.async_class_outer()
        sync_class_value = catalog.group.sync_class()
        sync_class_outer_value = catalog.group.sync_class_outer()
        sync_class_metadata = list(bindings(catalog.group.sync_class))
        sync_class_outer_metadata = list(
            bindings(catalog.group.sync_class_outer)
        )
        sync_class_stream = list(catalog.group.sync_class_stream())
        sync_class_stream_outer = list(catalog.group.sync_class_stream_outer())
        sync_stream_metadata = list(bindings(catalog.group.sync_class_stream))
        sync_stream_outer_metadata = list(
            bindings(catalog.group.sync_class_stream_outer)
        )
        async_class_stream = [
            value async for value in catalog.group.async_class_stream()
        ]
        async_class_stream_outer = [
            value async for value in catalog.group.async_class_stream_outer()
        ]
        async_class_stream_metadata = list(
            bindings(catalog.group.async_class_stream)
        )
        async_class_stream_outer_metadata = list(
            bindings(catalog.group.async_class_stream_outer)
        )
        prepared_class_stream = [
            value async for value in catalog.group.prepared_class_stream()
        ]
        prepared_metadata = list(bindings(catalog.group.prepared_class_stream))
        sync_values = list(catalog.group.sync_stream())
        async_values = [value async for value in catalog.group.async_stream()]
        async_static = [
            value async for value in catalog.group.async_static_stream()
        ]
        async_static_outer = [
            value async for value in catalog.group.async_static_stream_outer()
        ]
    metadata = list(bindings(vars(group_type)["sync_static"]))
    async_metadata = list(bindings(vars(group_type)["async_static_stream"]))
    outer_metadata = list(
        bindings(vars(group_type)["async_static_stream_outer"])
    )
    async_function_metadata = list(bindings(vars(group_type)["async_static"]))
    async_function_outer_metadata = list(
        bindings(vars(group_type)["async_static_outer"])
    )
    class_metadata = list(bindings(vars(group_type)["async_class"]))
    class_outer_metadata = list(bindings(vars(group_type)["async_class_outer"]))

    # then
    assert inherited == "catalog"
    assert overridden == "group catalog"
    assert static == "catalog"
    assert static_values == ["catalog"]
    assert async_static_value == "catalog"
    assert async_static_outer_value == "catalog"
    assert len(async_function_metadata) == 1
    assert len(async_function_outer_metadata) == 1
    assert async_class_value == "Group:catalog"
    assert async_class_outer_value == "Group:catalog"
    assert len(class_metadata) == 2
    assert len(class_outer_metadata) == 1
    assert await group_type.async_class() == "Group:default"
    assert sync_class_value == sync_class_outer_value == "Group:catalog"
    assert len(sync_class_metadata) == 2
    assert len(sync_class_outer_metadata) == 1
    assert group_type.sync_class() == "Group:default"
    assert len(list(bindings(group_type.sync_class))) == 2
    assert sync_class_stream == sync_class_stream_outer == ["Group:catalog"]
    assert len(sync_stream_metadata) == 2
    assert len(sync_stream_outer_metadata) == 1
    assert list(group_type.sync_class_stream()) == ["Group:default"]
    assert async_class_stream == async_class_stream_outer == ["Group:catalog"]
    assert len(async_class_stream_metadata) == 2
    assert len(async_class_stream_outer_metadata) == 2
    assert prepared_class_stream == ["Group:catalog"]
    assert prepared_metadata == [prepared_binding]
    assert [value async for value in group_type.async_class_stream()] == [
        "Group:default"
    ]
    assert len(list(bindings(group_type.async_class_stream))) == 2
    assert sync_values == ["catalog"]
    assert async_values == ["catalog"]
    assert async_static == ["catalog"]
    assert async_static_outer == ["catalog"]
    assert len(async_metadata) == 2
    assert len(outer_metadata) == 1
    assert group_type.sync_static() == "default"
    assert len(metadata) == 1
    assert isinstance(metadata[0], OperationBinding)
    assert metadata[0].value == Operation.QUERY


def test_static_method_keeps_only_explicit_bindings() -> None:
    # given
    binding = Binding()

    def mark[T](target: T) -> T:
        return declare(target, binding)

    class Group:
        @staticmethod
        @mark
        @mark
        def find() -> int:
            return 7

    # when
    declared = declare_action(Group, Binding())
    result = declared().find()
    metadata = list(bindings(vars(declared)["find"]))

    # then
    assert result == 7
    assert metadata == [binding, binding]


def test_sync_action_keeps_only_explicit_bindings() -> None:
    # given
    binding = Binding()

    def mark[T](target: T) -> T:
        return declare(target, binding)

    @mark
    @mark
    def find() -> int:
        return 7

    interface = Binding()

    # when
    declared = declare_action(find, interface)
    result = declared()
    metadata = list(bindings(declared))

    # then
    assert result == 7
    assert metadata == [interface, binding, binding]


def test_wrapped_action_keeps_only_explicit_bindings() -> None:
    # given
    binding = Binding()

    def original() -> int:
        return 7

    declare(original, binding)

    @wraps(original)
    def wrapped() -> int:
        return original()

    declare(wrapped, binding)

    # when
    metadata = list(bindings(wrapped))

    # then
    assert metadata == [binding, binding]
