"""Static actions keep Python descriptor behavior and action dependencies."""

from pathlib import Path

import pytest

from fastsprout.actions import action
from fastsprout.core import Depends
from tests.type_checking import TypeChecker


@pytest.mark.parametrize("grouped", [False, True])
async def test_action_wraps_staticmethod(grouped: bool) -> None:
    # given
    calls: list[str] = []

    def check() -> None:
        calls.append("check")

    class Group:
        @action(dependencies=[Depends(check)])
        @staticmethod
        async def label(value: str = "value") -> str:
            return value

    if grouped:
        action(Group)

    # when
    direct = await Group.label("class")
    instance = await Group().label("instance")

    # then
    assert (direct, instance) == ("class", "instance")
    assert calls == ["check", "check"]


def test_static_action_typing(type_checker: TypeChecker) -> None:
    type_checker.check(Path(__file__).with_name("static_action_typing.py.txt"))
