"""Adapters can only retrieve available facades from an active host."""

from weakref import ref

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Facadeable, Module, Moduleable


class Public(Facade): ...


class Missing(Facade): ...


class Adapter:
    def __init__(self) -> None:
        self.modules: tuple[Moduleable[Facadeable, BaseSettings], ...] = (
            Module(Public),
        )
        self.host: Hostable | None = None
        self.facade: Public | None = None
        self.missing: FastSproutError | None = None

    def include(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.modules += modules

    async def __call__(self, host: Hostable) -> None:
        self.host = host
        self.facade = host.get(Public)
        try:
            host.get(Missing)
        except FastSproutError as error:
            self.missing = error


@pytest.mark.parametrize("after_shutdown", [False, True])
async def test_host_unavailable_facade_errors(after_shutdown: bool) -> None:
    # given
    adapter = Adapter()

    # when
    await Boot(adapter).run()

    # then
    assert isinstance(adapter.facade, Public)
    facade_ref = ref(adapter.facade)
    adapter.facade = None
    assert facade_ref() is None
    failure: FastSproutError | None
    if after_shutdown:
        assert adapter.host is not None
        with pytest.raises(FastSproutError) as error:
            adapter.host.get(Public)
        failure = error.value
        expected = "Facade is not active: Public"
    else:
        failure = adapter.missing
        expected = "Facade is not active: Missing"
    assert isinstance(failure, FastSproutError)
    assert isinstance(failure, RuntimeError)
    assert str(failure) == expected
