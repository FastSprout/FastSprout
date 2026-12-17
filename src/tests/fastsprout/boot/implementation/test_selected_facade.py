from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module
from .test_discovery_regressions import AdapterWithoutFacadeLookup


class Ready(Facade):
    pass


@pytest.mark.parametrize("facade", [[], 42, str, None])
async def test_invalid_selected_facade_fails_before_startup(
    facade: object,
) -> None:
    configured: list[bool] = []
    ready = Module(Ready, configure=lambda _: configured.append(True))
    invalid = Module(Ready)
    if facade is None:
        del invalid.facade
    else:
        vars(invalid)["facade"] = facade

    with pytest.raises(FastSproutError, match="Invalid module facade"):
        await Boot(AdapterWithoutFacadeLookup(ready, invalid)).run()

    assert configured == []


@pytest.mark.asyncio
async def test_provider_error_reports_actual_type(
    installed_modules: Path,
) -> None:
    # given
    facade = load_installed_module("example_a").Public

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[facade] = lambda: 1

    module = Module(facade, configure=configure)

    # when
    with pytest.raises(FastSproutError, match="Public returned int"):
        await Boot(AdapterWithoutFacadeLookup(module)).run()
