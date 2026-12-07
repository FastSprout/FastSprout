import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Module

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
