from collections.abc import AsyncIterator, Awaitable, Sequence

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.modular import Facade, Facadeable, Module, Moduleable

type Declaration = Moduleable[Facadeable, BaseSettings]


class Public(Facade):
    def __init__(self) -> None:
        pytest.fail("facade was constructed with invalid settings")


class Adapter:
    def __init__(self, module: Declaration) -> None:
        self.modules: Sequence[Declaration] = (module,)

    def include(self, *modules: Declaration) -> None:
        self.modules = (*self.modules, *modules)

    async def __call__(self, host: Hostable) -> None:
        pytest.fail("adapter ran with invalid settings")


@pytest.mark.parametrize("via_boot", [False, True])
@pytest.mark.parametrize(
    ("field", "message"),
    [("settings", r"BaseSettings.*int"), ("configure", r"callable.*int")],
)
async def test_invalid_declarations_are_rejected_before_construction(
    via_boot: bool, field: str, message: str
) -> None:
    configured: list[bool] = []
    module = Module(Public, configure=lambda _: configured.append(True))
    vars(module)[field] = 123

    with pytest.raises(FastSproutError, match=message):
        if via_boot:
            await Boot(Adapter(module)).run()
        else:
            async with module:
                pytest.fail("invalid declaration was accepted")

    assert configured == []


@pytest.mark.parametrize("via_boot", [False, True])
@pytest.mark.parametrize("wrapped", [False, True])
async def test_async_configuration_is_rejected_before_construction(
    via_boot: bool, wrapped: bool
) -> None:
    # given
    async def configure(injector: DependencyInjector) -> None:
        pytest.fail("asynchronous configuration was executed")

    def wrapper(injector: DependencyInjector) -> Awaitable[None]:
        return configure(injector)

    module = Module(Public)
    vars(module)["configure"] = wrapper if wrapped else configure

    # when
    with pytest.raises(FastSproutError) as error:
        if via_boot:
            await Boot(Adapter(module)).run()
        else:
            async with module:
                pytest.fail("invalid declaration was accepted")

    # then
    assert (
        str(error.value)
        == "Module configure must complete synchronously, got coroutine"
    )


async def test_invalid_settings_close_previously_started_modules() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[str]:
        events.append("open")
        try:
            yield "resource"
        finally:
            events.append("close")

    class Ready(Facade):
        def __init__(self, value: str = Depends(resource)) -> None:
            self.value = value

    ready = Module(Ready)
    invalid = Module(Public)
    vars(invalid)["settings"] = 123
    adapter = Adapter(ready)
    adapter.include(invalid)

    with pytest.raises(FastSproutError, match=r"BaseSettings.*int"):
        await Boot(adapter).run()

    assert events == ["open", "close"]
    async with ready:
        assert events == ["open", "close", "open"]
    assert events == ["open", "close", "open", "close"]
