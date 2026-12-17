"""Interface metadata on native actions."""

from collections.abc import AsyncIterator, Generator
from functools import wraps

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
    class GroupService:
        # Exercise class-level declaration and preserve the original method descriptor.
        # pylint: disable-next=missing-action-decorator
        async def find(self) -> int:
            return 7

    # when
    result = await GroupService().find()
    metadata = list(bindings(GroupService))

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
    class GroupService:
        # pylint: disable-next=missing-action-decorator
        async def find(self) -> int:
            return 7

    original = vars(GroupService)["find"]
    binding = Binding()

    # when
    declared = declare_action(GroupService, binding)

    # then
    assert declared is GroupService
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
