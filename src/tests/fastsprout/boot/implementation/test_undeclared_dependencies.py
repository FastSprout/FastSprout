"""A required facade must come from its module or an explicit provider."""

from pathlib import Path

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot, Hostable
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module
from .test_runtime import Adapter


@pytest.fixture(params=["absent", "extra", "python"])
def undeclared_consumer(
    installed_modules: Path, request: pytest.FixtureRequest
) -> None:
    metadata = installed_modules / "example_b-1.0.dist-info" / "METADATA"
    replacement = {
        "absent": "",
        "extra": (
            "Provides-Extra: runtime\n"
            'Requires-Dist: example-a>=1; extra == "runtime"\n'
        ),
        "python": 'Requires-Dist: example-a>=1; python_version < "3"\n',
    }[request.param]
    metadata.write_text(
        metadata.read_text().replace(
            "Requires-Dist: example-a>=1\n", replacement
        )
    )


@pytest.mark.usefixtures("undeclared_consumer")
@pytest.mark.parametrize("select_provider", [False, True])
async def test_boot_does_not_construct_an_undeclared_facade(
    select_provider: bool,
) -> None:
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
    modules = (
        (first.module, second.module) if select_provider else (second.module,)
    )
    adapter = Adapter(*modules)

    with pytest.raises(
        FastSproutError,
        match=r"example_a\.Public is not a declared dependency of example_b\.Public",
    ):
        await Boot(adapter).run()

    assert first.events == (
        ["open", "init", "close"] if select_provider else []
    )
    assert adapter.values == []


@pytest.mark.usefixtures("undeclared_consumer")
async def test_explicit_module_provider_can_supply_undeclared_facade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = load_installed_module("example_a")
    selected = load_installed_module("example_b").module
    alternative = object.__new__(first.Public)
    alternative.text = "stub"
    original = selected.configure

    def configure(injector: DependencyInjector) -> None:
        original(injector)
        injector.dependency_providers[first.Public] = lambda: alternative

    monkeypatch.setattr(selected, "configure", configure)
    adapter = Adapter(selected)

    await Boot(adapter).run()

    assert adapter.values == ["stubB"]
    assert first.events == []


@pytest.mark.usefixtures("installed_modules")
async def test_undeclared_facade_is_not_constructed_by_a_native_action() -> (
    None
):
    first = load_installed_module("example_a")

    @action
    async def read_action(other: object = Depends(first.Public)) -> object:
        return other

    class Consumer(Facade):
        read = read_action

    class ActionAdapter(Adapter):
        async def __call__(self, host: Hostable) -> None:
            with pytest.raises(
                FastSproutError, match="not a declared dependency"
            ):
                await host.get(Consumer).read()

    await Boot(ActionAdapter(Module(Consumer))).run()

    assert first.events == []
