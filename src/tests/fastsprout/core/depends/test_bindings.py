"""Argument bindings are only available during their action invocation."""

import asyncio
from weakref import ref

from fastsprout.actions import action
from fastsprout.core import Depends, inject_depends


async def test_child_does_not_inherit_expired_action_arguments() -> None:
    # given
    ready = asyncio.Event()

    class Label(str):
        pass

    def default_label(label: str = "default") -> str:
        return label

    @inject_depends
    def read_label(value: str = Depends(default_label)) -> str:
        return value

    async def read_after_action() -> str:
        await ready.wait()
        return read_label()

    @action
    async def start(label: str) -> tuple[str, asyncio.Task[str]]:
        assert label == "request"
        return str(read_label()), asyncio.create_task(read_after_action())

    # when
    label = Label("request")
    argument = ref(label)
    during, child = await start(label)
    del label
    retained = argument() is not None
    ready.set()
    after = await child

    # then
    assert during == "request"
    assert after == "default"
    assert not retained
