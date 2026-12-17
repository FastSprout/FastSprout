import asyncio
from collections.abc import Sequence

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import DataS, Service, action
from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, Depends
from fastsprout.data.entity import BaseEntity
from fastsprout.modular import Facade, Facadeable, Module, Moduleable

type Declaration = Moduleable[Facadeable, BaseSettings]


class Settings(BaseSettings):
    value: str


class TestSettings(Settings):
    __test__ = False


class OtherSettings(BaseSettings):
    value: str = "other"


class Public(Facade):
    def __init__(
        self,
        settings: Settings = Depends(),
        other: OtherSettings = Depends(),
    ) -> None:
        self.settings = settings
        self.other = other


class RecordEntity(BaseEntity[int]):
    pass


class LabelsService(Service):
    def __init__(self, settings: Settings = Depends()) -> None:
        super().__init__()
        self.initial = settings

    @action
    async def read(self, settings: Settings = Depends()) -> Settings:
        await asyncio.sleep(0)
        return settings


class RecordsService(DataS[RecordEntity]):
    def __init__(self, settings: Settings = Depends()) -> None:
        super().__init__()
        self.initial = settings

    @action
    async def read_settings(self, settings: Settings = Depends()) -> Settings:
        await asyncio.sleep(0)
        return settings


class Catalog(Facade):
    labels: LabelsService
    records: RecordsService


async def test_subclass_settings_resolve_as_the_declared_type() -> None:
    settings = TestSettings(value="test")
    async with Module(Public, settings) as facade:
        assert facade.settings is settings
        assert type(facade.other) is OtherSettings
        assert facade.other.value == "other"


async def test_configured_provider_can_override_base_settings() -> None:
    settings = TestSettings(value="module")
    replacement = Settings(value="override")

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[Settings] = lambda: replacement

    async with Module(Public, settings, configure=configure) as facade:
        assert facade.settings is replacement


async def test_independent_boot_runs_keep_subclass_settings() -> None:
    class Adapter:
        def __init__(self, module: Module[Public, TestSettings]) -> None:
            self.modules: Sequence[Declaration] = (module,)
            self.observed: Settings | None = None

        def include(self, *modules: Declaration) -> None:
            self.modules = (*self.modules, *modules)

        async def __call__(self, host: Hostable) -> None:
            await asyncio.sleep(0)
            self.observed = host.get(Public).settings

    first = TestSettings(value="first")
    second = TestSettings(value="second")
    first_adapter = Adapter(Module(Public, first))
    second_adapter = Adapter(Module(Public, second))

    await asyncio.gather(Boot(first_adapter).run(), Boot(second_adapter).run())

    assert first_adapter.observed is first
    assert second_adapter.observed is second


async def test_services_and_crud_receive_their_module_settings() -> None:
    # given
    async def activate(settings: Settings) -> tuple[Settings, ...]:
        async with Module(Catalog, settings) as catalog:
            label, record = await asyncio.gather(
                catalog.labels.read(), catalog.records.read_settings()
            )
            return (
                catalog.labels.initial,
                label,
                catalog.records.initial,
                record,
            )

    first, second = Settings(value="first"), Settings(value="second")

    # when
    results = await asyncio.gather(activate(first), activate(second))

    # then
    assert all(value is first for value in results[0])
    assert all(value is second for value in results[1])


async def test_settings_class_reaches_service_and_crud(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    declaration = Module(Catalog, TestSettings)
    monkeypatch.setenv("VALUE", "from-environment")

    # when
    async with declaration as catalog:
        label = await catalog.labels.read()
        record = await catalog.records.read_settings()
        initial = (catalog.labels.initial, catalog.records.initial)

    # then
    assert label is record is initial[0] is initial[1]
    assert label.value == "from-environment"
