from __future__ import annotations

import typing
from types import SimpleNamespace
from typing import TYPE_CHECKING, Annotated

import pytest
from pydantic_settings import BaseSettings

from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.modular import Facade, Module

if TYPE_CHECKING:
    from collections.abc import Mapping

    ConstructorValue = str
    OptionalDependency = Annotated[Mapping[str, str] | None, Depends()]


class Settings(BaseSettings):
    value: str = "default"


class Public(Facade):
    field: Mapping[str, str]

    def __init__(self, settings: Settings = Depends()) -> None:
        self.settings = settings


async def test_module_allows_typing_only_facade_field() -> None:
    async with Module(Public, Settings(value="module")) as facade:
        assert facade.settings.value == "module"


async def test_injector_supports_generated_settings_signature() -> None:
    settings = await DependencyInjector().aresolve(Depends(Settings), Settings)
    assert settings.value == "default"


@pytest.mark.parametrize(
    "annotation",
    [
        "Mapping[str, str] | None",
        "'Mapping[str, str] | None'",
        "typing.Optional[Mapping[str, str]]",
        "OptionalAlias[Mapping[str, str]]",
        "typing.Union[None, Mapping[str, str]]",
        typing.Optional["Mapping[str, str]"],
    ],
)
async def test_module_allows_typing_only_optional_parameter(
    annotation: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    class OptionalPublic(Facade):
        def __init__(
            self,
            settings: Settings = Depends(),
            optional: Mapping[str, str] | None = None,
        ) -> None:
            self.settings = settings
            self.optional = optional

    OptionalPublic.__init__.__annotations__["optional"] = annotation
    monkeypatch.setitem(globals(), "OptionalAlias", typing.Optional)

    # when
    async with Module(OptionalPublic, Settings(value="module")) as facade:
        settings, optional = facade.settings, facade.optional

    # then
    assert settings.value == "module"
    assert optional is None


async def test_optional_annotation_does_not_hide_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    class Explicit(Facade):
        def __init__(
            self, value: Annotated[Mapping[str, str] | None, Depends()] = None
        ) -> None:
            self.value = value

    class Aliased(Facade):
        def __init__(self, value: OptionalDependency = None) -> None:
            self.value = value

    class Shadowed(Facade):
        def __init__(self, value: Mapping[str, str] | None = None) -> None:
            self.value = value

    Shadowed.__init__.__annotations__["value"] = (
        "OptionalAlias[Mapping[str, str], Depends()]"
    )
    monkeypatch.setitem(globals(), "OptionalAlias", Annotated)

    # when
    with pytest.raises(FastSproutError, match="Mapping") as explicit:
        async with Module(Explicit):
            pytest.fail("The explicit marker was skipped")
    with pytest.raises(FastSproutError, match="OptionalDependency") as aliased:
        async with Module(Aliased):
            pytest.fail("The unavailable alias was skipped")
    with pytest.raises(FastSproutError, match="Mapping") as shadowed:
        async with Module(Shadowed):
            pytest.fail("The shadowed marker was skipped")

    # then
    assert isinstance(explicit.value.__cause__, NameError)
    assert isinstance(aliased.value.__cause__, NameError)
    assert isinstance(shadowed.value.__cause__, NameError)


async def test_custom_qualified_optional_name_cannot_hide_a_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class PublicWithAlias(Facade):
        def __init__(self, value: Mapping[str, str] | None = None) -> None:
            self.value = value

    PublicWithAlias.__init__.__annotations__["value"] = (
        "aliases.Optional[Mapping[str, str], Depends()]"
    )
    monkeypatch.setitem(
        globals(), "aliases", SimpleNamespace(Optional=Annotated)
    )

    with pytest.raises(FastSproutError, match="Mapping"):
        async with Module(PublicWithAlias):
            pytest.fail("The custom marker was skipped")


def constructor_value(settings: Settings = Depends()) -> str:
    return settings.value


@pytest.mark.parametrize(
    "value_type",
    [
        "ConstructorValue",
        "ConstructorContracts.Value",
        "typing.Union[str, ConstructorContracts.Value]",
    ],
)
async def test_module_uses_postponed_explicit_provider(
    value_type: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Contracts:
        if TYPE_CHECKING:
            Value = str

    monkeypatch.setitem(globals(), "ConstructorContracts", Contracts)

    class PublicWithProvider(Facade):
        def __init__(
            self, value: Annotated[ConstructorValue, Depends(constructor_value)]
        ) -> None:
            self.value = value

    monkeypatch.setitem(
        PublicWithProvider.__init__.__annotations__,
        "value",
        f"Annotated[{value_type}, Depends(constructor_value)]",
    )

    async with Module(PublicWithProvider, Settings(value="owned")) as facade:
        assert facade.value == "owned"
