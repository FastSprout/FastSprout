"""A stopped host closes streams that are still waiting for the consumer."""

import asyncio
import sys
from collections.abc import AsyncGenerator, Awaitable, Callable

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import Depends, FastSproutError, inject_depends
from fastsprout.core.depends.scope import isolate_stream
from fastsprout.modular import Facade, Facadeable, Module, Moduleable

from ...modular.implementation.test_facade_method_settings import Settings

type Declaration = Moduleable[Facadeable, BaseSettings]


async def run_boot(
    boot: Boot, failure_type: type[BaseException] | None
) -> BaseException | None:
    if failure_type is None:
        await boot.run()
        return None
    with pytest.raises(
        ExceptionGroup if failure_type is ValueError else failure_type
    ) as caught:
        await boot.run()
    return caught.value


def observed_stream(
    seen: list[tuple[str, BaseException | None]], *, recover: bool
) -> AsyncGenerator[str, None]:
    @isolate_stream
    async def rows() -> AsyncGenerator[str, None]:
        label = inject_depends.resolve(Depends(), Settings).label
        try:
            yield label
            pytest.fail("Shutdown read the next item")
        except ExceptionGroup:
            if not recover:
                raise
        finally:
            label = inject_depends.resolve(Depends(), Settings).label
            error = sys.exception()
            seen.append(
                (label, None if isinstance(error, GeneratorExit) else error)
            )

    return rows()


async def close(stream: AsyncGenerator[str, None] | None) -> None:
    if stream is not None:
        await stream.aclose()


@pytest.mark.parametrize(
    ("failure_type", "recover"),
    [
        (None, False),
        (ValueError, False),
        (asyncio.CancelledError, False),
        (ValueError, True),
    ],
)
async def test_boot_closes_suspended_module_stream(
    failure_type: type[BaseException] | None, recover: bool
) -> None:
    seen: list[tuple[str, BaseException | None]] = []
    failure = failure_type("adapter interrupted") if failure_type else None

    @action
    async def open_stream() -> AsyncGenerator[str, None]:
        stream = observed_stream(seen, recover=recover)
        assert await anext(stream) == "catalog"
        return stream

    class Catalog(Facade):
        open: Callable[[], Awaitable[AsyncGenerator[str, None]]] = open_stream

    class Adapter:
        modules: tuple[Declaration, ...] = (
            Module(Catalog, Settings(label="catalog")),
        )
        stream: AsyncGenerator[str, None] | None = None

        def include(self, *modules: Declaration) -> None:
            self.modules += modules

        async def __call__(self, host: Hostable) -> None:
            self.stream = await host.get(Catalog).open()
            if failure is not None:
                raise failure

    adapter = Adapter()
    try:
        expected = await run_boot(Boot(adapter), failure_type)
        assert seen == [("catalog", None if recover else expected)]
        assert adapter.stream is not None
        with pytest.raises(FastSproutError, match="activation is closed"):
            await anext(adapter.stream)
    finally:
        await close(adapter.stream)
