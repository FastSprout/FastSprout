"""Router dependencies receive operation arguments with type-only hints."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from fastsprout.core import Depends
from fastsprout.data.router import DataR
from fastsprout.data.router.implementation.dependencies import (
    AbilityDependencies,
)

if TYPE_CHECKING:
    import builtins as contracts

    OperationName = str


async def test_guard_receives_operation_with_type_only_annotation() -> None:
    # given
    operations: list[str] = []

    class Guard:
        def __init__(self, operation: OperationName) -> None:
            operations.append(operation)

    async def create() -> None: ...

    # when
    await AbilityDependencies(DataR(), (Depends(Guard),)).check(create)

    # then
    assert operations == ["create"]


def configured_operation() -> str:
    return "provided"


async def test_guard_explicit_provider_overrides_operation() -> None:
    # given
    operations: list[str] = []

    class Guard:
        def __init__(
            self, operation: OperationName = Depends(configured_operation)
        ) -> None:
            operations.append(operation)

    async def create() -> None: ...

    # when
    await AbilityDependencies(DataR(), (Depends(Guard),)).check(create)

    # then
    assert operations == ["provided"]


async def test_guard_annotated_provider_overrides_operation() -> None:
    # given
    operations: list[str] = []

    class Guard:
        def __init__(
            self,
            operation: Annotated[OperationName, Depends(configured_operation)],
        ) -> None:
            operations.append(operation)

    async def create() -> None: ...

    # when
    await AbilityDependencies(DataR(), (Depends(Guard),)).check(create)

    # then
    assert operations == ["provided"]


async def test_guard_provider_with_qualified_type_only_annotation() -> None:
    # given
    operations: list[str] = []

    class Guard:
        def __init__(
            self,
            operation: Annotated[contracts.str, Depends(configured_operation)],
        ) -> None:
            operations.append(operation)

    async def create() -> None: ...

    # when
    await AbilityDependencies(DataR(), (Depends(Guard),)).check(create)

    # then
    assert operations == ["provided"]
