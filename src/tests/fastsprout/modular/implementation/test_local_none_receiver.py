"""Explicit and inherited action receivers remain distinct."""

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.interfaces.common import Binding, declare_action
from fastsprout.modular import Facade, Module


async def test_explicit_none_receiver_does_not_use_enclosing_group() -> None:
    # given
    import pytest

    @action
    class Group:
        def identify(self) -> object:
            return self

        def read(self, value: object = Depends(identify)) -> object:
            return value

        async def outer(self) -> object:
            return Group.read(None)

    declare_action(Group, Binding())
    group = Group()

    # when / then
    with pytest.raises(TypeError, match="self"):
        await group.outer()


async def test_none_receiver_does_not_use_owned_group() -> None:
    # given
    import pytest

    @action
    class Group:
        def identify(self) -> object:
            return self

        def read(self, value: object = Depends(identify)) -> object:
            return value

        async def outer(self) -> object:
            return Group.read(None)

    declare_action(Group, Binding())

    class Public(Facade):
        group: Group

    async with Module(Public) as public:
        # when / then
        with pytest.raises(TypeError, match="self"):
            await public.group.outer()


async def test_standalone_sync_function_keeps_enclosing_receiver() -> None:
    # given
    from fastsprout.core.depends.invocation import sync_dependencies

    @action
    class Group:
        def identify(self) -> int:
            return id(self)

        async def outer(self) -> int:
            return helper()

    def read(value: int = Depends(Group.identify)) -> int:
        return value

    helper = sync_dependencies(read, receiver=False)
    group = Group()

    # when
    result = await group.outer()

    # then
    assert result == id(group)


async def test_none_receiver_for_generator_does_not_use_enclosing_group() -> (
    None
):
    # given
    from collections.abc import Iterator

    import pytest

    @action
    class Group:
        def identify(self) -> object:
            return self

        def stream(self, value: object = Depends(identify)) -> Iterator[object]:
            yield value

        async def outer(self) -> list[object]:
            return list(Group.stream(None))

    declare_action(Group, Binding())
    group = Group()

    # when / then
    with pytest.raises(TypeError, match="self"):
        await group.outer()
