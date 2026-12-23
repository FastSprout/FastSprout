"""Local method dependencies with aliases and wrappers."""

# Exercise discovery through the original descriptor and its wrappers.

from fastsprout.actions import action
from fastsprout.core import Depends


async def test_local_method_dependency_supports_an_aliased_method() -> None:
    # given
    @action
    class GroupService:
        # pylint: disable-next=missing-action-decorator
        async def original(self) -> int:
            return id(self)

        alias = original

        # pylint: disable-next=missing-action-decorator
        async def read(self, value: int = Depends(original)) -> int:
            return value

        del original

    group = GroupService()

    # when
    result = await group.read()

    # then
    assert result == id(group)


async def test_unrelated_wrapping_cycle_does_not_hide_local_method() -> None:
    # given
    @action
    class GroupService:
        # pylint: disable-next=missing-action-decorator
        async def unrelated(self) -> None:
            pass

        # pylint: disable-next=missing-action-decorator
        async def identify(self) -> int:
            return id(self)

        # pylint: disable-next=missing-action-decorator
        async def read(self, value: int = Depends(identify)) -> int:
            return value

    unrelated = vars(GroupService)["unrelated"].__wrapped__
    unrelated.__wrapped__ = unrelated
    group = GroupService()

    # when
    result = await group.read()

    # then
    assert result == id(group)


async def test_callable_field_without_descriptor_is_ignored() -> None:
    # given
    class Callback:
        def __call__(self) -> int:
            return 0

    @action
    class GroupService:
        unrelated = Callback()

        # pylint: disable-next=missing-action-decorator
        async def identify(self) -> int:
            return id(self)

        # pylint: disable-next=missing-action-decorator
        async def read(self, value: int = Depends(identify)) -> int:
            return value

    group = GroupService()

    # when
    result = await group.read()

    # then
    assert result == id(group)
