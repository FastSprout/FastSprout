from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from pydantic_settings import BaseSettings

from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.modular import Facade, Module

if TYPE_CHECKING:
    from collections.abc import Mapping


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


@pytest.mark.xfail(
    strict=True,
    raises=FastSproutError,
    reason="Unrelated constructor parameter annotations are still resolved",
)
async def test_module_allows_typing_only_optional_parameter() -> None:
    class OptionalPublic(Facade):
        def __init__(
            self,
            settings: Settings = Depends(),
            optional: Mapping[str, str] | None = None,
        ) -> None:
            self.settings = settings
            self.optional = optional

    try:
        async with Module(OptionalPublic, Settings(value="module")) as facade:
            assert facade.settings.value == "module"
            assert facade.optional is None
    except FastSproutError as error:
        assert "Mapping" in str(error)
        raise
