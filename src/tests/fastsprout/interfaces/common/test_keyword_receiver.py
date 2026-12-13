"""Module settings for group methods called with a named receiver."""

from collections.abc import Iterator

from pydantic_settings import BaseSettings

from fastsprout.core import Depends
from fastsprout.interfaces.common import Binding, declare_action
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    value: str = "default"


class Prices:
    def read(this, settings: Settings = Depends()) -> str:  # noqa: N805
        return settings.value

    def values(this, settings: Settings = Depends()) -> Iterator[str]:  # noqa: N805
        yield settings.value


declare_action(Prices, Binding())


class Catalog(Facade):
    prices: Prices


async def test_named_receiver_uses_its_module_settings() -> None:
    async with Module(Catalog, Settings(value="owned")) as catalog:
        assert Prices.read(this=catalog.prices) == "owned"


async def test_named_receiver_preserves_settings_during_iteration() -> None:
    async with Module(Catalog, Settings(value="owned")) as catalog:
        assert list(Prices.values(this=catalog.prices)) == ["owned"]
