"""Test installed module dependency composition."""

from collections.abc import Sequence
from graphlib import CycleError
from importlib import import_module
from pathlib import Path

import pytest
from packaging.requirements import InvalidRequirement
from pydantic_settings import BaseSettings

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.modular import Facadeable, Module, Moduleable

type Declaration = Moduleable[Facadeable, BaseSettings]


class Adapter:
    def __init__(self, *modules: Declaration) -> None:
        self.selected = modules
        self.values: list[str] = []
        self.settings: list[BaseSettings] = []

    @property
    def modules(self) -> Sequence[Declaration]:
        return self.selected

    def include(self, *modules: Declaration) -> None:
        self.selected += modules

    async def __call__(self, host: Hostable) -> None:
        facade = import_module("example_b").Public
        public = host.get(facade)
        self.values.append(public.result)
        self.settings.append(public.settings)


@pytest.mark.asyncio
async def test_installed_dependency_is_shared_and_not_selected(
    installed_modules: Path,
) -> None:
    # given
    metadata = installed_modules / "example_b-1.0.dist-info" / "METADATA"
    metadata.write_text(
        metadata.read_text()
        + "Requires-Dist: packaging\n"
        + 'Requires-Dist: absent-package; python_version < "3"\n'
    )
    selected = import_module("example_b").module
    first, second = Adapter(selected), Adapter(selected)

    # when
    await Boot(first, second).run()

    # then
    assert first.values == second.values == ["AB"]
    assert first.modules == second.modules == (selected,)
    assert first.settings[0] is selected.settings
    assert second.settings[0] is selected.settings
    assert import_module("example_a").events == ["open", "init", "close"]
    assert import_module("example_b").events == ["configured"]


@pytest.mark.asyncio
async def test_cycle_fails_before_startup(installed_modules: Path) -> None:
    # given
    metadata = installed_modules / "example_a-1.0.dist-info" / "METADATA"
    metadata.write_text(metadata.read_text() + "Requires-Dist: example-b>=1\n")
    selected = import_module("example_b").module

    # when
    with pytest.raises(
        FastSproutError, match="Cyclic module dependencies"
    ) as error:
        await Boot(Adapter(selected)).run()

    # then
    path = str(error.value).removeprefix("Cyclic module dependencies: ")
    facades = path.split(" -> ")
    assert facades[0] == facades[-1]
    assert set(facades) == {"example_a.Public", "example_b.Public"}
    assert isinstance(error.value.__cause__, CycleError)
    assert import_module("example_a").events == []


@pytest.mark.asyncio
async def test_conflicting_settings_are_not_silently_selected(
    installed_modules: Path,
) -> None:
    # given
    facade = import_module("example_b").Public
    first, second = Module(facade), Module(facade)

    # when
    with pytest.raises(FastSproutError, match="Conflicting declarations"):
        await Boot(Adapter(first), Adapter(second)).run()

    # then
    assert import_module("example_a").events == []


@pytest.mark.asyncio
async def test_missing_local_provider_fails_before_startup(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    info.write_text("[fastsprout.modules]\na = example_a:Public\n")
    selected = import_module("example_b").module

    # when
    with pytest.raises(FastSproutError, match="No local implementation"):
        await Boot(Adapter(selected)).run()

    # then
    assert import_module("example_a").events == []


@pytest.mark.asyncio
async def test_missing_distribution_fails_before_startup(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info"
    info.rename(installed_modules / "uninstalled-example-a")
    selected = import_module("example_b").module

    # when
    with pytest.raises(
        FastSproutError, match="Missing required distribution example-a"
    ):
        await Boot(Adapter(selected)).run()

    # then
    assert import_module("example_a").events == []
    assert import_module("example_b").events == []


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["example-a", "example-b"])
async def test_invalid_dependency_metadata_fails_before_startup(
    installed_modules: Path, name: str
) -> None:
    # given
    metadata = (
        installed_modules
        / f"{name.replace('-', '_')}-1.0.dist-info"
        / "METADATA"
    )
    metadata.write_text(metadata.read_text() + "Requires-Dist: invalid>=!\n")
    selected = import_module("example_b").module

    # when
    with pytest.raises(FastSproutError) as error:
        await Boot(Adapter(selected)).run()

    # then
    assert name in str(error.value)
    assert "invalid>=!" in str(error.value)
    assert isinstance(error.value.__cause__, InvalidRequirement)
    assert import_module("example_a").events == []
    assert import_module("example_b").events == []


@pytest.mark.asyncio
async def test_facade_entrypoint_can_reexport_from_another_package(
    installed_modules: Path,
) -> None:
    # given
    (installed_modules / "public_alias.py").write_text(
        "from example_b import Public\n"
    )
    info = installed_modules / "example_b-1.0.dist-info" / "entry_points.txt"
    info.write_text(
        "[fastsprout.modules]\nb = public_alias:Public\n"
        "[fastsprout.implementations]\nb = example_b:module\n"
    )
    selected = import_module("example_b").module
    adapter = Adapter(selected)

    # when
    await Boot(adapter).run()

    # then
    assert adapter.values == ["AB"]
    assert import_module("example_a").events == ["open", "init", "close"]


@pytest.mark.asyncio
async def test_unrelated_broken_facade_does_not_block_selected_modules(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "unrelated-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: unrelated\nVersion: 1.0\n"
    )
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\nmissing = unavailable_contract:Public\n"
    )
    adapter = Adapter(import_module("example_b").module)

    # when
    await Boot(adapter).run()

    # then
    assert adapter.values == ["AB"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "group, entry, expected",
    [
        ("modules", "example_a:resource", "Invalid facade entry point"),
        ("implementations", "example_a:resource", "Module implementation"),
    ],
)
async def test_invalid_entrypoints_raise_framework_error(
    installed_modules: Path, group: str, entry: str, expected: str
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    field = "example_a:Public" if group == "modules" else "example_a:module"
    info.write_text(info.read_text().replace(field, entry))
    selected = import_module("example_b").module

    # when
    with pytest.raises(FastSproutError, match=expected):
        await Boot(Adapter(selected)).run()

    # then
    assert import_module("example_a").events == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("settings", "Module settings must be BaseSettings, got int"),
        ("configure", "Module configure must be callable, got int"),
    ],
)
async def test_invalid_structural_module_configuration_raises_framework_error(
    installed_modules: Path, field: str, message: str
) -> None:
    # given
    source = installed_modules / "example_a.py"
    with source.open("a") as stream:
        stream.write(
            f"bad_module = IndependentModule()\nbad_module.{field} = 1\n"
        )
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    info.write_text(
        info.read_text().replace("example_a:module", "example_a:bad_module")
    )
    selected = import_module("example_b").module

    # when
    with pytest.raises(FastSproutError, match=message):
        await Boot(Adapter(selected)).run()

    # then
    assert import_module("example_a").events == []


@pytest.mark.asyncio
async def test_unloadable_entrypoint_reports_framework_error(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    info.write_text(
        info.read_text().replace("example_a:Public", "missing_module:Public")
    )
    selected = import_module("example_b").module

    # when
    with pytest.raises(
        FastSproutError, match="Cannot load entry point"
    ) as error:
        await Boot(Adapter(selected)).run()

    # then
    assert isinstance(error.value.__cause__, ModuleNotFoundError)
    assert import_module("example_a").events == []


def fail_configuration(injector: DependencyInjector) -> None:
    raise FastSproutError("startup failed")


@pytest.mark.asyncio
async def test_startup_failure_closes_dependency_resources(
    installed_modules: Path,
) -> None:
    # given
    original = import_module("example_b").module
    selected = Module(
        original.facade, original.settings, configure=fail_configuration
    )

    # when
    with pytest.raises(FastSproutError, match="startup failed"):
        await Boot(Adapter(selected)).run()

    # then
    assert import_module("example_a").events == ["open", "init", "close"]


async def test_non_module_package_and_inactive_requirements_do_not_add_modules(
    installed_modules: Path,
) -> None:
    consumer = installed_modules / "example_b-1.0.dist-info" / "METADATA"
    consumer.write_text(
        consumer.read_text()
        + "Requires-Dist: example-utility>=1\n"
        + 'Requires-Dist: example-absent; python_version < "3"\n'
    )
    ordinary = installed_modules / "example_utility-1.0.dist-info"
    ordinary.mkdir()
    (ordinary / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: example-utility\nVersion: 1.0\n"
    )
    selected = import_module("example_b")
    adapter = Adapter(selected.module)

    await Boot(adapter).run()

    assert adapter.values == ["AB"]
    assert adapter.modules == (selected.module,)
