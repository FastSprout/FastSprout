import pytest

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.modular import Facade, Module

from .test_class_action_ownership import Label, LabelPublic, ReadLabel, Settings

PRIVATE_READER = "_reader"


class StructuralLabel:
    __slots__ = ()
    reads: int

    def __init__(self) -> None:
        setattr(self, PRIVATE_READER, ReadLabel())
        self.reads = 0

    @property
    def read(self) -> ReadLabel:
        self.reads += 1
        return getattr(self, PRIVATE_READER)

    @classmethod
    def __help__(cls) -> str:
        return "Label"


class RegularLabel(StructuralLabel): ...


class SlottedLabel(StructuralLabel):
    __slots__ = (PRIVATE_READER, "reads")


@pytest.mark.parametrize("facade_type", [RegularLabel, SlottedLabel])
async def test_structural_property_keeps_private_action_owner(
    facade_type: type[StructuralLabel],
) -> None:
    # given
    settings = Settings(value="owner")
    resolved: list[str] = []

    def provide_settings() -> Settings:
        resolved.append("resolved")
        return settings

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[Settings] = provide_settings

    # when
    async with Module(facade_type, settings, configure=configure) as facade:
        assert facade.reads == 0
        read = facade.read
        result = await read(Label(value="payload"))
        same = read is facade.read

    # then
    assert result.value == "owner:payload"
    assert same
    with pytest.raises(FastSproutError, match="Module activation is closed"):
        await read(Label(value="payload"))
    assert resolved == ["resolved"]


async def test_structural_private_action_keeps_its_foreign_owner() -> None:
    # given
    async with Module(LabelPublic, Settings(value="owner")) as owner:
        reader = owner.read

        class Consumer:
            def __init__(self) -> None:
                setattr(self, PRIVATE_READER, reader)

            @classmethod
            def __help__(cls) -> str:
                return "Consumer"

        # when
        async with Module(Consumer, Settings(value="consumer")) as consumer:
            private_reader: ReadLabel = getattr(consumer, PRIVATE_READER)
            same = private_reader is reader
            result = await private_reader(Label(value="payload"))

        # then
        assert same
        assert result.value == "owner:payload"
        assert (await reader(Label(value="again"))).value == "owner:again"


async def test_unused_private_class_action_is_not_claimed() -> None:
    # given
    reader = ReadLabel()

    class Unrelated:
        @classmethod
        def __help__(cls) -> str:
            return "Unrelated"

    setattr(Unrelated, PRIVATE_READER, reader)

    # when
    async with Module(Unrelated, Settings(value="owner")):
        result = await reader(Label(value="payload"))

    # then
    assert result.value == "default:payload"


async def test_failed_activation_releases_private_action() -> None:
    # given
    private = ReadLabel()
    async with Module(LabelPublic, Settings(value="owner")) as owner:

        class Invalid:
            stolen: ReadLabel = owner.read

            def __init__(self) -> None:
                setattr(self, PRIVATE_READER, private)

            @classmethod
            def __help__(cls) -> str:
                return "Invalid"

        # when
        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Invalid):
                pytest.fail("A foreign action was accepted")

    class Independent(Facade):
        read: ReadLabel = private

    # then
    async with Module(Independent, Settings(value="independent")) as facade:
        assert (await facade.read(Label(value="payload"))).value == (
            "independent:payload"
        )
