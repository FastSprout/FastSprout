"""Individual facade actions use their owning module's settings."""

from collections.abc import Awaitable, Callable

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import Action, action
from fastsprout.core import Depends, FastSproutError, Schema, dataclass
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    value: str = "default"


@dataclass(frozen=True, kw_only=True)
class Label(Schema):
    value: str


class ReadLabel(Action[Label, Label]):
    async def __call__(
        self, payload: Label, /, settings: Settings = Depends()
    ) -> Label:
        return Label(value=f"{settings.value}:{payload.value}")


class LabelPublic:
    __slots__ = ("read",)

    read: ReadLabel

    def __init__(self) -> None:
        self.read = ReadLabel()

    @classmethod
    def __help__(cls) -> str:
        return "Read a label"


@pytest.mark.parametrize("as_dependency", [False, True])
async def test_class_action_uses_its_module_settings(
    as_dependency: bool,
) -> None:
    payload = Label(value="payload")
    async with Module(LabelPublic, Settings(value="owner")) as facade:
        read = facade.read

        @action
        async def read_direct(
            settings: Settings = Depends(),
        ) -> tuple[str, str]:
            return (await read(payload)).value, settings.value

        @action
        async def read_injected(
            payload: Label,
            result: Label = Depends(read),
            settings: Settings = Depends(),
        ) -> tuple[str, str]:
            return result.value, settings.value

        class Consumer(Facade):
            direct: Callable[[], Awaitable[tuple[str, str]]] = read_direct
            injected: Callable[[Label], Awaitable[tuple[str, str]]] = (
                read_injected
            )

        async with Module(Consumer, Settings(value="consumer")) as consumer:
            if as_dependency:
                result = await consumer.injected(payload)
            else:
                result = await consumer.direct()
        assert result == ("owner:payload", "consumer")
        assert read is facade.read

    with pytest.raises(FastSproutError, match="Module activation is closed"):
        await read(payload)


@pytest.mark.parametrize("in_group", [False, True])
async def test_class_action_cannot_be_exposed_by_another_module(
    in_group: bool,
) -> None:
    # given
    async with Module(LabelPublic, Settings(value="owner")) as facade:

        class InvalidPublic(Facade):
            read: ReadLabel = facade.read

        @action
        class InvalidActionsService:
            read = facade.read

        class InvalidGroupPublic(Facade):
            actions: InvalidActionsService = InvalidActionsService()

        invalid = (
            Module(InvalidGroupPublic) if in_group else Module(InvalidPublic)
        )

        # when
        with pytest.raises(
            FastSproutError,
            match=r"(InvalidPublic|InvalidGroupPublic\.actions)\.read exposes ReadLabel already owned by a module",
        ):
            async with invalid:
                pytest.fail("A foreign action was accepted")

        # then
        assert (
            await facade.read(Label(value="payload"))
        ).value == "owner:payload"


async def test_class_action_property_preserves_its_module_ownership() -> None:
    class PropertyLabel(Facade):
        def __init__(self) -> None:
            self.reader = ReadLabel()

        @property
        def read(self) -> ReadLabel:
            return self.reader

    payload = Label(value="payload")
    async with Module(PropertyLabel, Settings(value="owner")) as facade:
        read = facade.read

        class InvalidPublic(Facade):
            @property
            def read(self) -> ReadLabel:
                return read

        async with Module(InvalidPublic) as invalid:
            with pytest.raises(
                FastSproutError, match=r"InvalidPublic\.read.*owned"
            ):
                _ = invalid.read

        assert (await read(payload)).value == "owner:payload"
        assert facade.read is read

    with pytest.raises(FastSproutError, match="Module activation is closed"):
        await read(payload)


async def test_unannotated_facade_field_cannot_reexport_action() -> None:
    # given
    async with Module(LabelPublic, Settings(value="owner")) as facade:

        class InvalidPublic(Facade):
            read = facade.read

        # when
        with pytest.raises(
            FastSproutError, match=r"InvalidPublic\.read.*already owned"
        ):
            async with Module(InvalidPublic):
                pytest.fail("A foreign action was accepted")

        # then
        assert (await facade.read(Label(value="payload"))).value == (
            "owner:payload"
        )
