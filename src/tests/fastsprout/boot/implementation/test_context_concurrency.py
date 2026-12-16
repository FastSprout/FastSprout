"""Preserve request context across module dependencies and independent hosts."""

import asyncio
import sys
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import Context, Depends, Schema, dataclass
from fastsprout.modular import Facade, Module

from .test_runtime import Declaration


@dataclass
class Request(Schema):
    label: str


class CatalogSettings(BaseSettings):
    name: str = "catalog"


class OrderSettings(BaseSettings):
    name: str


@dataclass
class CatalogName:
    def __call__(self, settings: CatalogSettings = Depends()) -> str:
        return settings.name


@dataclass
class OrderName:
    def __call__(self, settings: OrderSettings = Depends()) -> str:
        return settings.name


catalog_name: str = Depends(CatalogName())
order_name: str = Depends(OrderName())
catalog_settings: CatalogSettings = Depends()
order_settings: OrderSettings = Depends()
existing: Request = Context()


@action
class CatalogActionsService:
    async def read(
        self, request: Request = existing, name: str = catalog_name
    ) -> Request:
        assert name == "catalog"
        return request


@action
async def catalog_read(request: Request = existing) -> Request:
    return request


class CatalogFacade(Facade):
    actions: CatalogActionsService
    read = catalog_read

    def __init__(self, settings: CatalogSettings = catalog_settings) -> None:
        self.settings = settings
        self.actions = CatalogActionsService()


async def resource(
    label: str,
    events: list[str],
    errors: list[BaseException | None] | None = None,
) -> AsyncGenerator[Request, None]:
    events.append(f"open:{label}")
    try:
        yield Request(label)
    finally:
        events.append(f"close:{label}")
        if errors is not None:
            errors.append(sys.exception())


catalog_dependency: CatalogFacade = Depends()
provided: Request = Context(resource)


@action
class OrderActionsService:
    def __init__(self, catalog: CatalogFacade) -> None:
        self.catalog = catalog

    async def execute(
        self,
        label: str,
        events: list[str],
        barrier: asyncio.Barrier,
        request: Request = provided,
        name: str = order_name,
    ) -> tuple[Request, Request]:
        assert label.startswith(name)
        await barrier.wait()
        return request, await self.catalog.actions.read()

    async def interrupted(
        self,
        label: str,
        events: list[str],
        errors: list[BaseException | None],
        started: asyncio.Event,
        failure: ValueError | None,
        request: Request = provided,
        name: str = order_name,
    ) -> None:
        assert name == "default"
        assert await self.catalog.actions.read() is request
        started.set()
        if failure is not None:
            raise failure
        await asyncio.Event().wait()


@action
async def orders_execute(
    label: str,
    events: list[str],
    barrier: asyncio.Barrier,
    request: Request = provided,
    catalog: CatalogFacade = catalog_dependency,
) -> tuple[Request, Request]:
    await barrier.wait()
    return request, await catalog.read()


class OrdersFacade(Facade):
    actions: OrderActionsService
    execute = orders_execute

    def __init__(
        self,
        catalog: CatalogFacade = catalog_dependency,
        settings: OrderSettings = order_settings,
    ) -> None:
        self.catalog = catalog
        self.settings = settings
        self.actions = OrderActionsService(catalog)


catalog_module = Module(CatalogFacade, CatalogSettings())
orders_module = Module(OrdersFacade, OrderSettings(name="default"))


class Adapter:
    def __init__(
        self,
        name: str,
        barrier: asyncio.Barrier,
        events: list[str],
        *,
        grouped: bool = False,
    ) -> None:
        self.modules: tuple[Declaration, ...] = (
            Module(OrdersFacade, OrderSettings(name=name)),
        )
        self.barrier = barrier
        self.events = events
        self.grouped = grouped
        self.facade: OrdersFacade | None = None
        self.results: list[tuple[Request, Request]] = []

    def include(self, *modules: Declaration) -> None:
        self.modules += modules

    async def __call__(self, host: Hostable) -> None:
        self.facade = host.get(OrdersFacade)
        name = self.facade.settings.name
        execute = (
            self.facade.actions.execute if self.grouped else self.facade.execute
        )
        self.results = list(
            await asyncio.gather(
                execute(f"{name}-1", self.events, self.barrier),
                execute(f"{name}-2", self.events, self.barrier),
            )
        )


def install_module_metadata(installed_modules: Path) -> None:
    for package, contract, implementation in (
        ("a", "CatalogFacade", "catalog_module"),
        ("b", "OrdersFacade", "orders_module"),
    ):
        info = installed_modules / f"example_{package}-1.0.dist-info"
        (info / "entry_points.txt").write_text(
            f"[fastsprout.modules]\n{package} = {__name__}:{contract}\n"
            f"[fastsprout.implementations]\n"
            f"{package} = {__name__}:{implementation}\n"
        )


@pytest.mark.parametrize("grouped", [False, True])
async def test_context_isolated_across_requests_and_hosts(
    installed_modules: Path, grouped: bool
) -> None:
    install_module_metadata(installed_modules)
    barrier = asyncio.Barrier(4)
    events: list[str] = []
    first = Adapter("first", barrier, events, grouped=grouped)
    second = Adapter("second", barrier, events, grouped=grouped)
    hosts = (Boot(first), Boot(second))

    async with asyncio.timeout(3):
        await asyncio.gather(*(host.run() for host in hosts))
        assert {root.label for root, _ in first.results} == {
            "first-1",
            "first-2",
        }
        assert {root.label for root, _ in second.results} == {
            "second-1",
            "second-2",
        }
        initial = [
            pair for adapter in (first, second) for pair in adapter.results
        ]
        first_facade, second_facade = first.facade, second.facade
        await asyncio.gather(*(host.run() for host in hosts))

    results = initial + [
        pair for adapter in (first, second) for pair in adapter.results
    ]
    labels = {"first-1", "first-2", "second-1", "second-2"}
    assert {root.label for root, _ in first.results} == {"first-1", "first-2"}
    assert {root.label for root, _ in second.results} == {
        "second-1",
        "second-2",
    }
    assert all(root is nested for root, nested in results)
    assert len({id(root) for root, nested in results}) == 8
    assert first.facade is not None and second.facade is not None
    assert first.facade is not second.facade
    assert first.facade.catalog is not second.facade.catalog
    assert first.facade is not first_facade
    assert second.facade is not second_facade
    expected = [
        f"{state}:{label}" for state in ("open", "close") for label in labels
    ]
    assert sorted(events) == sorted(expected * 2)


@pytest.mark.parametrize("cancel", [False, True])
async def test_group_context_closes_after_failure_or_cancellation(  # noqa: C901
    installed_modules: Path, cancel: bool
) -> None:
    install_module_metadata(installed_modules)
    events: list[str] = []
    errors: list[BaseException | None] = []
    started = asyncio.Event()
    failure = ValueError("request failed")
    label = "default-request"

    class FailureAdapter:
        modules: tuple[Declaration, ...] = (orders_module,)

        def include(self, *modules: Declaration) -> None:
            self.modules += modules

        async def __call__(self, host: Hostable) -> None:
            actions = host.get(OrdersFacade).actions
            task = asyncio.create_task(
                actions.interrupted(
                    label,
                    events,
                    errors,
                    started,
                    None if cancel else failure,
                )
            )
            task.add_done_callback(lambda _: started.set())
            await started.wait()
            if cancel:
                task.cancel()
            expected = asyncio.CancelledError if cancel else ValueError
            with pytest.raises(expected) as caught:
                await task
            if not cancel:
                assert caught.value is failure
            request, nested = await actions.execute(
                label, events, asyncio.Barrier(1)
            )
            assert request is nested

    async with asyncio.timeout(3):
        await Boot(FailureAdapter()).run()
    assert events == [f"open:{label}", f"close:{label}"] * 2
    assert len(errors) == 1
    if cancel:
        assert isinstance(errors[0], asyncio.CancelledError)
    else:
        assert errors[0] is failure
