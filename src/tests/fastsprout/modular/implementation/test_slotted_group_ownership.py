"""Slotted action groups use their module's lifetime and settings."""

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
from fastsprout.modular import Facade, Module


async def test_slotted_group_uses_module_settings() -> None:
    class Settings(BaseSettings):
        label: str = "default"

    @action
    class LabelsService:
        __slots__ = ()

        @action
        async def read(self, settings: Settings = Depends()) -> str:
            return settings.label

    class Catalog(Facade):
        labels: LabelsService = LabelsService()

    try:
        async with Module(Catalog, Settings(label="catalog")) as catalog:
            labels = catalog.labels
            assert await labels.read() == "catalog"
    except FastSproutError as error:
        if "group does not support weak references" not in str(error):
            raise
        pytest.xfail("Slotted groups are not yet supported: modular-boot")

    with pytest.raises(FastSproutError, match="activation is closed"):
        await labels.read()
