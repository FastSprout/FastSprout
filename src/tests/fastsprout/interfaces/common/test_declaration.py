"""Behavior of interface declarations on action groups."""

from collections.abc import AsyncIterator, Iterator

from fastsprout.core import Depends
from fastsprout.interfaces.common import (
    Binding,
    Operation,
    bindings,
    declare_action,
)
from fastsprout.interfaces.common.declaration import (
    OperationBinding,
    prepare_static_method,
)


async def test_declared_group_keeps_python_method_binding() -> None:
    # given
    binding = Binding()

    class Group:
        async def instance(self) -> str:
            return "instance"

        @staticmethod
        async def static() -> str:
            return "static"

        @classmethod
        async def named(cls) -> str:
            return cls.__name__

        async def stream(self) -> AsyncIterator[str]:
            yield "stream"

    # when
    declared = declare_action(Group, binding)
    group = declared()
    results = (
        await group.instance(),
        await group.static(),
        await group.named(),
        [item async for item in group.stream()],
    )

    # then
    assert results == ("instance", "static", "Group", ["stream"])
    assert list(bindings(declared)) == [binding]


def test_add_interface_binding_to_prepared_static_sync_action() -> None:
    # given
    def double(value: int) -> int:
        return value * 2

    action = prepare_static_method(staticmethod(double))
    binding = OperationBinding(Operation.QUERY)

    # when
    declared = declare_action(action, binding)

    # then
    assert declared is action
    assert tuple(bindings(action)) == (binding,)


async def test_standalone_async_generator_resolves_dependencies() -> None:
    # given
    async def stream(value: int = Depends(lambda: 7)) -> AsyncIterator[int]:
        yield value

    binding = Binding()
    declared = declare_action(stream, binding)

    # when
    result = [value async for value in declared()]

    # then
    assert result == [7]
    assert tuple(bindings(declared)) == (binding,)


async def test_standalone_sync_generator_resolves_dependencies() -> None:
    # given
    def stream(value: int = Depends(lambda: 7)) -> Iterator[int]:
        yield value

    binding = Binding()
    declared = declare_action(stream, binding)

    # when
    result = list(declared())

    # then
    assert result == [7]
    assert tuple(bindings(declared)) == (binding,)
