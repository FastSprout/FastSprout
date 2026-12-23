"""Use constructor dependency metadata when its value type is unavailable."""

from typing import TYPE_CHECKING, Annotated, Literal, Optional

import pytest

from fastsprout.core import DependencyInjector, Depends, FastSproutError

if TYPE_CHECKING:
    TypeOnly = str

type TypeOnlyAlias = TypeOnly


class Ready:
    value = "ready"


type Injected[T] = Annotated[T, Depends()]
type ReadyValue = Injected[Ready]


def test_generic_alias_provides_implicit_dependency_type() -> None:
    # given
    class Public:
        def __init__(self, dependency: ReadyValue) -> None:
            self.value = dependency.value

    # when
    result = DependencyInjector().resolve(Depends(Public), Public)

    # then
    assert result.value == "ready"


class Contracts:
    if TYPE_CHECKING:
        TypeOnly = str


def provide() -> str:
    return "configured"


def test_unavailable_alias_keeps_parameter_default() -> None:
    # given
    class Public:
        def __init__(self, value: TypeOnlyAlias = "default") -> None:
            self.value = value

    # when
    result = DependencyInjector().resolve(Depends(Public), Public)

    # then
    assert result.value == "default"


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_runtime_optional_annotation_preserves_default(
    asynchronous: bool,
) -> None:
    # given
    class Public:
        def __init__(
            self,
            configured: str = Depends(provide),
            value: "TypeOnly | None" = None,
        ) -> None:
            self.configured = configured
            self.value = value

    Public.__init__.__annotations__["value"] = Optional["TypeOnly"]
    injector = DependencyInjector()

    # when
    result = (
        await injector.aresolve(Depends(Public), Public)
        if asynchronous
        else injector.resolve(Depends(Public), Public)
    )

    # then
    assert result.configured == "configured"
    assert result.value is None


async def test_runtime_optional_dependency_still_requires_type() -> None:
    # given
    class Public:
        def __init__(self, value: "TypeOnly | None" = Depends()) -> None:
            self.value = value

    Public.__init__.__annotations__["value"] = Optional["TypeOnly"]

    # when
    with pytest.raises(FastSproutError, match="TypeOnly") as error:
        await DependencyInjector().aresolve(Depends(Public), Public)

    # then
    assert isinstance(error.value.__cause__, NameError)


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_runtime_annotated_explicit_provider(asynchronous: bool) -> None:
    # given
    class Public:
        def __init__(
            self, value: Annotated["TypeOnly", Depends(provide)]
        ) -> None:
            self.value = value

    injector = DependencyInjector()

    # when
    result = (
        await injector.aresolve(Depends(Public), Public)
        if asynchronous
        else injector.resolve(Depends(Public), Public)
    )

    # then
    assert result.value == "configured"


async def test_runtime_annotated_implicit_provider_requires_type() -> None:
    # given
    class Public:
        def __init__(self, value: Annotated["TypeOnly", Depends()]) -> None:
            self.value = value

    # when
    with pytest.raises(FastSproutError, match="TypeOnly") as error:
        await DependencyInjector().aresolve(Depends(Public), Public)

    # then
    assert isinstance(error.value.__cause__, NameError)


@pytest.mark.parametrize(
    "hint",
    [
        "Contracts.TypeOnly",
        "'Contracts.TypeOnly'",
        "Annotated[Contracts.TypeOnly, Depends(provide)]",
        Annotated["Contracts.TypeOnly", Depends(provide)],
    ],
)
async def test_qualified_type_only_annotation_keeps_explicit_provider(
    hint: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Public:
        def __init__(
            self, value: "Contracts.TypeOnly" = Depends(provide)
        ) -> None:
            self.value = value

    monkeypatch.setitem(Public.__init__.__annotations__, "value", hint)
    result = await DependencyInjector().aresolve(Depends(Public), Public)

    assert result.value == "configured"


def test_missing_qualified_dependency_reports_framework_error() -> None:
    class Public:
        def __init__(self, value: "Contracts.TypeOnly" = Depends()) -> None:
            self.value = value

    with pytest.raises(FastSproutError, match="TypeOnly") as error:
        DependencyInjector().resolve(Depends(Public), Public)

    assert isinstance(error.value.__cause__, AttributeError)


def broken_metadata() -> object:
    return Contracts.TypeOnly


async def test_qualified_error_from_metadata_is_not_masked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Public:
        def __init__(self, value: str = Depends(provide)) -> None:
            self.value = value

    monkeypatch.setitem(
        Public.__init__.__annotations__,
        "value",
        "Annotated[str, broken_metadata()]",
    )

    with pytest.raises(AttributeError, match="TypeOnly") as error:
        await DependencyInjector().aresolve(Depends(Public), Public)

    assert error.value.obj is Contracts


@pytest.mark.parametrize(
    "hint",
    [
        "Contracts.TypeOnly | None",
        Optional["Contracts.TypeOnly"],
        Literal["literal"] | Optional["Contracts.TypeOnly"],
    ],
)
def test_qualified_optional_type_preserves_default(
    hint: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Public:
        def __init__(self, value: str | None = None) -> None:
            self.value = value

    monkeypatch.setitem(Public.__init__.__annotations__, "value", hint)
    result = DependencyInjector().resolve(Depends(Public), Public)

    assert result.value is None


def test_qualified_literal_value_is_not_treated_as_a_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Public:
        def __init__(self, value: str = Depends(provide)) -> None:
            self.value = value

    monkeypatch.setitem(
        Public.__init__.__annotations__, "value", "Literal[Contracts.TypeOnly]"
    )

    with pytest.raises(AttributeError, match="TypeOnly") as error:
        DependencyInjector().resolve(Depends(Public), Public)

    assert error.value.obj is Contracts


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("nested", [False, True])
async def test_resolved_class_annotations_are_evaluated_once(
    asynchronous: bool, nested: bool
) -> None:
    # given
    namespace = {"Depends": Depends, "seen": []}
    exec(
        "from __future__ import annotations\n"
        "def annotation():\n"
        "    seen.append('evaluated')\n"
        "    return str\n"
        "class Public:\n"
        "    def __init__(self, a: annotation() = Depends(lambda: 'value'), "
        "b: Missing = Depends(lambda: 1)):\n"
        "        self.values = a, b\n"
        "class Parent:\n"
        "    def __init__(self, child: Public = Depends()):\n"
        "        self.child = child\n",
        namespace,
    )
    public = namespace["Parent" if nested else "Public"]
    assert callable(public)
    injector = DependencyInjector()

    # when
    value = (
        await injector.aresolve(Depends(public), public)
        if asynchronous
        else injector.resolve(Depends(public), public)
    )

    # then
    if nested:
        value = vars(value)["child"]
    assert vars(value)["values"] == ("value", 1)
    assert namespace["seen"] == ["evaluated"]
