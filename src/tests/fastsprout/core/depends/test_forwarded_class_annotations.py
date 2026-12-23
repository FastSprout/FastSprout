"""Class dependency annotations and forwarded operation arguments."""

from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Annotated

import pytest

from fastsprout.core import DependencyInjector, Depends, FastSproutError

if TYPE_CHECKING:
    NotImported = str


def configured_operation() -> str:
    return "provided"


async def test_forwarded_operation_argument_with_type_only_annotation() -> None:
    # given
    operations: list[str] = []

    class Guard:
        def __init__(self, operation: NotImported) -> None:
            operations.append(operation)

    async def execute(operation: str) -> None: ...

    supplied = inspect.signature(execute).bind("create")

    # when
    await DependencyInjector().ainject(
        execute,
        ("create",),
        {},
        extra_dependencies=(Depends(Guard),),
        supplied=supplied,
    )

    # then
    assert operations == ["create"]


async def test_explicit_provider_takes_precedence() -> None:
    # given
    operations: list[str] = []

    def provider() -> str:
        return "provided"

    class Guard:
        def __init__(self, operation: str = Depends(provider)) -> None:
            operations.append(operation)

    async def execute(operation: str) -> None: ...

    supplied = inspect.signature(execute).bind("create")

    # when
    await DependencyInjector().ainject(
        execute,
        ("create",),
        {},
        extra_dependencies=(Depends(Guard),),
        supplied=supplied,
    )

    # then
    assert operations == ["provided"]


async def test_annotated_provider_takes_precedence() -> None:
    # given
    operations: list[str] = []

    class Guard:
        def __init__(
            self,
            operation: Annotated[str, Depends(configured_operation)],
        ) -> None:
            operations.append(operation)

    async def execute(operation: str) -> None: ...

    # when
    await DependencyInjector().ainject(
        execute,
        ("create",),
        {},
        extra_dependencies=(Depends(Guard),),
        supplied=inspect.signature(execute).bind("create"),
    )

    # then
    assert operations == ["provided"]


@pytest.mark.parametrize("evaluated", [False, True])
async def test_forwarding_preserves_annotated_explicit_provider(
    evaluated: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    operations: list[str] = []

    class Guard:
        def __init__(
            self,
            operation: Annotated[NotImported, Depends(configured_operation)],
        ) -> None:
            operations.append(operation)

    if evaluated:
        monkeypatch.setitem(
            Guard.__init__.__annotations__,
            "operation",
            Annotated["NotImported", Depends(configured_operation)],
        )

    async def execute(operation: str) -> None: ...

    # when
    await DependencyInjector().ainject(
        execute,
        ("create",),
        {},
        extra_dependencies=(Depends(Guard),),
        supplied=inspect.signature(execute).bind("create"),
    )

    # then
    assert operations == ["provided"]


def named_dependency() -> object:
    return Depends(configured_operation)


async def test_forward_reference_evaluates_provider_metadata_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metadata_evaluations: list[str] = []
    operations: list[str] = []

    def tracked_dependency() -> object:
        metadata_evaluations.append("read")
        return Depends(configured_operation)

    monkeypatch.setitem(globals(), "named_dependency", tracked_dependency)

    class Guard:
        def __init__(
            self, operation: Annotated[NotImported, named_dependency()]
        ) -> None:
            operations.append(operation)

    async def execute(operation: str) -> None: ...

    await DependencyInjector().ainject(
        execute,
        ("create",),
        {},
        extra_dependencies=(Depends(Guard),),
        supplied=inspect.signature(execute).bind("create"),
    )

    assert operations == ["provided"]
    assert metadata_evaluations == ["read"]


async def test_unavailable_metadata_does_not_enable_forwarding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Guard:
        def __init__(self, operation: NotImported) -> None:
            pytest.fail("The missing metadata was ignored")

    monkeypatch.setitem(
        Guard.__init__.__annotations__,
        "operation",
        "'Annotated[str, MissingMetadata]'",
    )

    async def execute(operation: str) -> None: ...

    with pytest.raises(FastSproutError, match="MissingMetadata") as error:
        await DependencyInjector().ainject(
            execute,
            ("create",),
            {},
            extra_dependencies=(Depends(Guard),),
            supplied=inspect.signature(execute).bind("create"),
        )

    assert isinstance(error.value.__cause__, NameError)
