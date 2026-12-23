"""Async actions preserve Python's class-scoped annotations."""

import inspect
import sys
from typing import Annotated

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.common import Binding
from fastsprout.interfaces.common.declaration import declare_action
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 14), reason="deferred annotations"
)


@pytest.mark.parametrize("assigned", [False, True])
@pytest.mark.parametrize("interface", [False, True])
def test_invalid_async_annotations_follow_python_class_scope(
    assigned: bool, interface: bool
) -> None:
    calls: list[int] = []

    def metadata() -> str:
        calls.append(1)
        return "metadata"

    class Source:
        async def list(self, value: Annotated[int, metadata()]) -> list[int]:
            return [value]

    class Target:
        list = Source.list

    selected = Target if assigned else Source
    with pytest.raises(TypeError) as native:
        inspect.signature(selected.list)
    assert calls == [1]
    calls.clear()

    rest(selected) if interface else declare_action(selected, Binding())
    assert calls == []

    with pytest.raises(TypeError, match="not subscriptable"):
        inspect.signature(selected.list)

    assert "not subscriptable" in str(native.value)
    assert calls == [1]


@pytest.mark.asyncio
@pytest.mark.parametrize("interface", [False, True])
async def test_assigned_async_action_uses_its_original_class_scope(
    interface: bool,
) -> None:
    calls: list[int] = []

    def metadata() -> str:
        calls.append(1)
        return "metadata"

    class ValueSchema(BaseSchema):
        value: int

    class Source:
        async def read(self) -> Annotated[list[ValueSchema], metadata()]:
            return [ValueSchema(value=4)]

    class Target:
        list = Source.read

    rest(Target) if interface else declare_action(Target, Binding())
    assert await Target().list() == [ValueSchema(value=4)]
    if interface:

        class Public(Facade):
            target: Target

        api = Rest()
        api.include(Module(Public))
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.post("/api/public/v0/target")
        assert response.json() == [{"value": 4}]
    assert calls == [1]
