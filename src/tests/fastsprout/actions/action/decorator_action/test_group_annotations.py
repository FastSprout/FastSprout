from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Annotated, ClassVar, Final

import pytest

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
from tests.type_checking import TypeChecker

if TYPE_CHECKING:

    class TypeOnly: ...


class Value:
    def __init__(self) -> None:
        self.amount = 7


async def test_unrelated_typing_only_field_does_not_block_group() -> None:
    @action
    class GroupService:
        unrelated: TypeOnly
        value: Value = Depends()

        @action
        async def read(self) -> int:
            return self.value.amount

    assert await GroupService().read() == 7


async def test_explicit_provider_ignores_typing_only_field() -> None:
    def provider() -> int:
        return 7

    @action
    class GroupService:
        unrelated: TypeOnly
        value: int = Depends(provider)

        @action
        async def read(self) -> int:
            return self.value

    assert await GroupService().read() == 7


async def test_implicit_provider_can_use_inherited_annotation() -> None:
    class Contract:
        value: Value

    @action
    class GroupService(Contract):
        unrelated: TypeOnly
        value = Depends()

        @action
        async def read(self) -> int:
            return self.value.amount

    assert await GroupService().read() == 7


async def test_inherited_dependency_uses_its_declaring_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contract = ModuleType("annotation_contract")
    monkeypatch.setitem(sys.modules, contract.__name__, contract)
    exec(
        "class Value:\n    amount = 7\nclass Contract:\n    value: Value\n",
        contract.__dict__,
    )
    consumer = ModuleType("annotation_consumer")
    consumer.__dict__.update(action=action, Depends=Depends)
    exec(
        "from annotation_contract import Contract\n"
        "class Value:\n"
        "    amount = 99\n"
        "@action\n"
        "class Group(Contract):\n"
        "    value = Depends()\n"
        "    async def read(self):\n"
        "        return self.value.amount\n",
        consumer.__dict__,
    )

    assert await consumer.Group().read() == 7


async def test_implicit_provider_unwraps_annotated() -> None:
    @action
    class GroupService:
        value: Annotated[Value, "metadata"] = Depends()

        @action
        async def read(self) -> int:
            return self.value.amount

    assert await GroupService().read() == 7


def test_generic_dependency_keeps_its_declared_type_parameter() -> None:
    @action
    class GroupService[T]:
        value: T = Depends()

    assert (
        GroupService.__dict__["value"].annotation
        is GroupService.__type_params__[0]
    )


def test_inherited_dependency_keeps_its_declaring_type_parameter() -> None:
    class Contract[T]:
        value: T

    @action
    class GroupService(Contract[int]):
        value = Depends()

    assert (
        GroupService.__dict__["value"].annotation is Contract.__type_params__[0]
    )


def test_dependency_preserves_class_only_annotations() -> None:
    @action
    class GroupService:
        shared: ClassVar[Value] = Depends()
        fixed: Final[Value] = Depends()

    assert GroupService.__dict__["shared"].annotation == ClassVar[Value]
    assert GroupService.__dict__["fixed"].annotation == Final[Value]


def test_implicit_provider_requires_annotation() -> None:
    with pytest.raises(FastSproutError, match="Missing dependency annotations"):

        @action
        class GroupService:
            value = Depends()


def test_unresolved_implicit_dependency_reports_framework_error() -> None:
    with pytest.raises(FastSproutError, match="TypeOnly") as error:

        @action
        class GroupService:
            value: TypeOnly = Depends()

    assert isinstance(error.value.__cause__, NameError)


@pytest.mark.skipif(sys.version_info < (3, 14), reason="Lazy annotations")
async def test_lazy_annotations_allow_typing_only_field() -> None:
    namespace = ModuleType(__name__)
    namespace.__dict__.update(action=action, Depends=Depends, Value=Value)
    code = compile(
        "@action\n"
        "class Group:\n"
        "    unrelated: TypeOnly\n"
        "    value: Value = Depends()\n"
        "    async def read(self):\n"
        "        return self.value.amount\n",
        "<lazy-group>",
        "exec",
        dont_inherit=True,
    )
    exec(code, namespace.__dict__)
    assert await namespace.Group().read() == 7


async def test_explicit_provider_does_not_require_field_annotation() -> None:
    # given
    def provider() -> int:
        return 7

    @action
    class GroupService:
        value = Depends(provider)

        @action
        async def read(self) -> int:
            return self.value

    # when
    result = await GroupService().read()

    # then
    assert result == 7


async def test_falsy_explicit_provider_does_not_require_annotation() -> None:
    # given
    class Provider:
        def __bool__(self) -> bool:
            return False

        def __call__(self) -> int:
            return 7

    @action
    class GroupService:
        value = Depends(Provider())

        @action
        async def read(self) -> int:
            return self.value

    # when
    result = await GroupService().read()

    # then
    assert result == 7


async def test_callable_annotation_remains_a_valid_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    module = ModuleType("callable_annotation_group")
    module.__dict__.update(action=action, Depends=Depends)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    exec(
        "def provider():\n    return 7\n"
        "@action\n"
        "class Group:\n"
        "    value: provider = Depends()\n"
        "    async def read(self):\n"
        "        return self.value\n",
        module.__dict__,
    )

    # when
    result = await module.Group().read()

    # then
    assert result == 7


def test_group_dependency_typing(type_checker: TypeChecker) -> None:
    type_checker.check(
        Path(__file__).with_name("group_dependency_typing.py.txt")
    )
