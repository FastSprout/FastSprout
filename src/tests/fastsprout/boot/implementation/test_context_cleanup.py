import asyncio
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.modular import Module

from .conftest import load_installed_module
from .test_context_concurrency import (
    OrdersFacade,
    install_module_metadata,
    orders_module,
)
from .test_runtime import Adapter, Declaration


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


def fail_configuration(injector: DependencyInjector) -> None:
    raise FastSproutError("startup failed")


@pytest.mark.asyncio
async def test_startup_failure_closes_dependency_resources(
    installed_modules: Path,
) -> None:
    # given
    original = load_installed_module("example_b").module
    selected = Module(
        original.facade, original.settings, configure=fail_configuration
    )

    # when
    with pytest.raises(FastSproutError, match="startup failed"):
        await Boot(Adapter(selected)).run()

    # then
    assert load_installed_module("example_a").events == [
        "open",
        "init",
        "close",
    ]
