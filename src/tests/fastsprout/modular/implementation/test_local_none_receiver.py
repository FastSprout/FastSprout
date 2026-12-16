"""Explicit and inherited action receivers remain distinct."""

from collections.abc import Iterator

import pytest

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.core.depends.invocation import sync_dependencies
from fastsprout.interfaces.common import Binding, declare_action
from fastsprout.modular import Facade, Module


async def test_explicit_none_receiver_does_not_use_enclosing_group() -> None:
    # given
    @action
    class GroupService:
        def identify(self) -> object:
            return self

        def read(self, value: object = Depends(identify)) -> object:
            return value

        async def outer(self) -> object:
            return GroupService.read(None)

    declare_action(GroupService, Binding())
    group = GroupService()

    # when
    with pytest.raises(TypeError) as caught:
        await group.outer()

    # then
    assert "self" in str(caught.value)


async def test_none_receiver_does_not_use_owned_group() -> None:
    # given
    @action
    class GroupService:
        def identify(self) -> object:
            return self

        def read(self, value: object = Depends(identify)) -> object:
            return value

        async def outer(self) -> object:
            return GroupService.read(None)

    declare_action(GroupService, Binding())

    class Public(Facade):
        group: GroupService

    async with Module(Public) as public:
        # when
        with pytest.raises(TypeError) as caught:
            await public.group.outer()

        # then
        assert "self" in str(caught.value)


async def test_standalone_sync_function_keeps_enclosing_receiver() -> None:
    # given
    @action
    class GroupService:
        def identify(self) -> int:
            return id(self)

        async def outer(self) -> int:
            return helper()

    def read(value: int = Depends(GroupService.identify)) -> int:
        return value

    helper = sync_dependencies(read, receiver=False)
    group = GroupService()

    # when
    result = await group.outer()

    # then
    assert result == id(group)


async def test_none_receiver_for_generator_does_not_use_enclosing_group() -> (
    None
):
    # given
    @action
    class GroupService:
        def identify(self) -> object:
            return self

        def stream(self, value: object = Depends(identify)) -> Iterator[object]:
            yield value

        async def outer(self) -> list[object]:
            return list(GroupService.stream(None))

    declare_action(GroupService, Binding())
    group = GroupService()

    # when
    with pytest.raises(TypeError) as caught:
        await group.outer()

    # then
    assert "self" in str(caught.value)
