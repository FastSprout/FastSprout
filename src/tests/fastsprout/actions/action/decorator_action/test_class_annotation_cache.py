"""Action invocations resolve class dependency annotations once."""

import asyncio

from fastsprout.actions import action
from fastsprout.core import Depends


async def test_nested_class_annotations_are_isolated_per_invocation() -> None:
    # given
    namespace = {"Depends": Depends, "seen": []}
    exec(
        "from __future__ import annotations\n"
        "def annotation():\n"
        "    seen.append('evaluated')\n"
        "    return str\n"
        "class Child:\n"
        "    def __init__(self, name: annotation() = Depends(lambda: 'value')):\n"
        "        self.name = name\n"
        "class Parent:\n"
        "    def __init__(self, child: Child = Depends()):\n"
        "        self.child = child\n",
        namespace,
    )
    parent = namespace["Parent"]
    assert callable(parent)

    @action(dependencies=[Depends(parent)])
    async def run() -> str:
        return "done"

    # when
    first = await run()
    first_evaluated_once = namespace["seen"] == ["evaluated"]
    remaining = await asyncio.gather(run(), run())

    # then
    assert first == "done"
    assert first_evaluated_once
    assert remaining == ["done", "done"]
    assert namespace["seen"] == ["evaluated"] * 3
