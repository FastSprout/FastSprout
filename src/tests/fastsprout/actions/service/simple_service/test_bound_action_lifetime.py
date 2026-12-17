import gc
from weakref import ref

from fastsprout.actions import Service, action


def test_self_referencing_bound_action_does_not_keep_service_alive() -> None:
    class ChecksService(Service):
        saved: object

        @action
        async def access(self) -> None:
            pass

    checks = ChecksService()
    checks.saved = checks.access
    reference = ref(checks)

    del checks
    gc.collect()

    assert reference() is None


async def test_saved_bound_action_keeps_service_alive_until_released() -> None:
    # given
    class ChecksService(Service):
        @action
        async def access(self) -> int:
            return 42

    checks = ChecksService()
    saved = checks.access
    reference = ref(checks)
    del checks
    gc.collect()

    # when
    result = await saved()
    del saved
    gc.collect()

    # then
    assert result == 42
    assert reference() is None


async def test_bound_actions_are_stable_for_slotted_groups() -> None:
    @action
    class ChecksService:
        __slots__ = ("value",)

        def __init__(self, value: int) -> None:
            self.value = value

        def __eq__(self, other: object) -> bool:
            return self is other

        @action
        async def access(self) -> int:
            return self.value

    first, second = ChecksService(1), ChecksService(2)
    first_action, second_action = first.access, second.access

    assert first.access is first_action
    assert second.access is second_action
    assert first_action is not second_action
    assert await first_action() == 1
    assert await second_action() == 2
