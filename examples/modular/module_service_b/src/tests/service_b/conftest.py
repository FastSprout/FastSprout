"""Run Service B while Boot discovers its installed provider."""

from typing import Awaitable, Callable, Sequence

import pytest
from fastsprout.boot import Boot, Hostable
from fastsprout.core import Schema, dataclass
from fastsprout.modular import Facadeable, Module, Moduleable
from pydantic_settings import BaseSettings

from service_b.facade import ServiceBFacade, ServiceBSettings
from service_b.module import module


@dataclass
class QuoteInvocationSchema(Schema):
    facade: ServiceBFacade
    label: str


class RunServiceB:
    def __init__(
        self,
        check: Callable[[ServiceBFacade], Awaitable[None]],
        settings: ServiceBSettings | None,
    ) -> None:
        self.check = check
        self.modules: Sequence[Moduleable[Facadeable, BaseSettings]] = ()
        self.include(
            Module(
                module.facade,
                settings if settings is not None else ServiceBSettings,
                configure=module.configure,
            )
        )

    def include(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.modules = (*self.modules, *modules)

    async def __call__(self, host: Hostable) -> None:
        self.host = host
        self.facade = host.get(ServiceBFacade)
        await self.check(self.facade)

    async def run(self) -> None:
        await Boot(self).run()
        assert not self.host.active


@pytest.fixture
def local_provider(monkeypatch: pytest.MonkeyPatch) -> type[RunServiceB]:
    monkeypatch.setenv("SERVICE_A_UNIT_PRICE", "7.25")
    return RunServiceB
