"""Installed-module settings and cleanup probes for DataS streams."""

import sys
from collections.abc import AsyncIterator

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import DataS, action
from fastsprout.core import DependencyInjector, Depends, inject_depends
from fastsprout.modular import Facade, Module

from ...common import Record


class Settings(BaseSettings):
    value: int = 0


class Public(Facade):
    records: DataS[Record]

    def __init__(self, records: DataS[Record] = Depends()) -> None:
        self.records = records


@action
async def current_settings(settings: Settings = Depends()) -> int:
    return settings.value


@pytest.fixture
def resource_errors() -> list[BaseException | None]:
    return []


@pytest.fixture
def modular_records(
    resource_errors: list[BaseException | None],
) -> tuple[Module[Public, Settings], list[int]]:
    seen: list[int] = []

    async def check(settings: Settings = Depends()) -> AsyncIterator[None]:
        seen.append(settings.value)
        try:
            yield
        finally:
            resource_errors.append(sys.exception())
            current = await inject_depends.aresolve(Depends(), Settings)
            seen.append(-current.value)

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[DataS[Record]] = lambda: DataS(
            Record, dependencies=[Depends(check)]
        )

    return Module(Public, Settings(value=7), configure=configure), seen
