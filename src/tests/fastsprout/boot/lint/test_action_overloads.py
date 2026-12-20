"""Recognize implemented actions with Python overload declarations."""

import astroid

from fastsprout.boot.lint.modular_actions import group_has_action


def test_overloads_do_not_hide_action_implementations() -> None:
    module = astroid.parse(
        "from typing import overload as signature\n"
        "import typing_extensions\n"
        "class Pricing:\n"
        "    @signature\n"
        "    async def lookup(self, value: str) -> str: ...\n"
        "    @typing_extensions.overload\n"
        "    async def lookup(self, value: int) -> int: ...\n"
        "    async def lookup(self, value): return value\n"
        "    @signature\n"
        "    async def stub_only(self, value: str) -> str: ...\n"
        "    @staticmethod\n"
        "    async def not_an_action(value): return value\n"
    )
    group = module["Pricing"]
    assert isinstance(group, astroid.nodes.ClassDef)
    assert group_has_action(group, "lookup")
    assert not group_has_action(group, "stub_only")
    assert not group_has_action(group, "not_an_action")
