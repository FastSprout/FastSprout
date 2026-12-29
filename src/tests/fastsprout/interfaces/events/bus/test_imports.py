import subprocess
import sys

import pytest

from fastsprout.testing.core import given, then, when


def test_public_event_contract_import_is_passive() -> None:
    # given
    client = """
import sys

from fastsprout.core import Depends, inject_depends

providers = dict(inject_depends.dependency_providers)
import fastsprout.actions as actions
import fastsprout.interfaces.events as events
from fastsprout.interfaces.events import Event, EventState
from fastsprout.modular import Facade

class QuotePreparedEvent(Event):
    quantity: int

class Public(Facade):
    pass

assert QuotePreparedEvent(quantity=3).quantity == 3
assert EventState is events.EventState
assert {'EventBus', 'pub', 'sub'} <= set(dir(events))
assert set(actions.__all__) <= set(dir(actions))
assert not hasattr(events, 'unknown_event_export')
assert not hasattr(actions, 'unknown_action_export')
assert not any(name.startswith('fastsprout.interfaces.events.backend') for name in sys.modules)
assert 'fastsprout.interfaces.events.bus' not in sys.modules
assert 'fastsprout.data' not in sys.modules
assert inject_depends.dependency_providers == providers

from fastsprout.data.events import CreateEvent
assert issubclass(CreateEvent, Event)
assert 'fastsprout.interfaces.events.bus' not in sys.modules
assert 'fastsprout.interfaces.rest' not in sys.modules

from fastsprout.interfaces.events import EventBus, pub, sub
from fastsprout.interfaces.events.bus import IN_MEMORY_EVENT_BUS
from fastsprout.interfaces.events.decorators import pub as implementation_pub
from fastsprout.interfaces.events.decorators import sub as implementation_sub

assert EventBus is events.EventBus
assert pub is implementation_pub and sub is implementation_sub
assert inject_depends.resolve(Depends(), EventBus) is IN_MEMORY_EVENT_BUS

from fastsprout.actions import (
    DataS, DataSable, ForkResult, Page, Service, Workflow, WriteOperation
)
from fastsprout.actions.service import DataS as ImplementationDataS
from fastsprout.actions.service.datas import Page as ImplementationPage
from fastsprout.actions.workflows import Workflow as ImplementationWorkflow

assert DataS is ImplementationDataS
assert Page is ImplementationPage
assert Workflow is ImplementationWorkflow
assert all((DataSable, ForkResult, Service, WriteOperation))
"""

    # when
    result = subprocess.run(
        [sys.executable, "-c", client],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )

    # then
    assert result.returncode == 0, result.stderr


class TestOptionalDependencies:
    @given("an interpreter with one missing events dependency")
    def client(self) -> str:
        return """
import asyncio
import sys
from importlib.abc import MetaPathFinder

class WithoutDependency(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.partition('.')[0] == sys.argv[1]:
            raise ModuleNotFoundError('Dependency is not installed', name=sys.argv[1])

sys.meta_path.insert(0, WithoutDependency())

from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.events import Event, EventBus, EventState
from fastsprout.interfaces.events.backend.implementation import InMemoryBroker

async def handler(event: Event) -> Event:
    return event

async def action() -> None:
    pass

async def main() -> None:
    broker = InMemoryBroker()
    bus = EventBus(broker)
    try:
        if sys.argv[1] == 'bubus':
            try:
                broker.native_bus()
            except ModuleNotFoundError as error:
                assert isinstance(error, FastSproutError)
                assert 'bubus' in str(error)
            else:
                raise AssertionError('Missing Bubus must be reported')
            broker.subscribe(Event, handler)
            state = EventState(Event())
            try:
                await broker.dispatch(state)
            except ModuleNotFoundError as error:
                assert isinstance(error, FastSproutError)
                assert 'bubus' in str(error)
            else:
                raise AssertionError('Dispatch must report missing Bubus')
            done, pending = await state.wait()
            assert done == [] and pending == []
            assert len(state.result.errors) == 1
            assert not broker.states and not broker.tasks and not broker.starts
        else:
            try:
                bus.schedule('* * * * *', action)
            except ModuleNotFoundError as error:
                assert isinstance(error, FastSproutError)
                assert 'cron' in str(error)
            else:
                raise AssertionError('Missing cron support must be reported')
        print('handled missing ' + sys.argv[1])
    finally:
        await broker.stop()

asyncio.run(main())
"""

    @when("the unavailable optional feature is requested")
    def checked(
        self, client: str, dependency: str
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-c", client, dependency],
            text=True,
            capture_output=True,
            check=False,
            timeout=15,
        )

    @pytest.mark.parametrize("dependency", ["bubus", "croniter"])
    @then(
        "the missing dependency is reported and incomplete work is cleaned up"
    )
    def test_missing_dependency(
        self, checked: subprocess.CompletedProcess[str], dependency: str
    ) -> None:
        assert checked.returncode == 0, checked.stdout + checked.stderr
        assert checked.stdout.strip() == f"handled missing {dependency}"
