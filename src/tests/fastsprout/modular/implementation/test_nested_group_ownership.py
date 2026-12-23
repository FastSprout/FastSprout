"""Nested groups keep their module's context outside adapters."""

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import Action, action
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    label: str = "default"


class LabelSchema(BaseSchema):
    label: str


class ReadLabel(Action[LabelSchema, LabelSchema]):
    async def __call__(
        self, value: LabelSchema, /, settings: Settings = Depends()
    ) -> LabelSchema:
        return LabelSchema(label=f"{settings.label}:{value.label}")


@action
class ChildService:
    @action
    async def read(self, settings: Settings = Depends()) -> LabelSchema:
        return LabelSchema(label=settings.label)


@action
class ParentService:
    def __init__(self, child: ChildService | None = None) -> None:
        self.child = child or ChildService()

    @property
    def description(self) -> str:
        pytest.fail("Binding evaluated a property")


class Catalog(Facade):
    parent: ParentService


async def test_nested_group_keeps_settings_and_closes_with_module() -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:
        child = catalog.parent.child
        saved = child.read
        assert catalog.parent.child is child
        assert (await saved()).label == "catalog"

    class Other(Facade):
        parent: ParentService

    async with Module(Other, Settings(label="other")) as other:
        with pytest.raises(FastSproutError, match="activation is closed"):
            await saved()
        assert (await other.parent.child.read()).label == "other"


async def test_nested_group_cannot_be_exposed_by_another_module() -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:
        child = catalog.parent.child

        class Other(Facade):
            parent: ParentService = ParentService(child)

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A nested group was exposed by another module")

        assert (await child.read()).label == "catalog"


async def test_nested_groups_are_independent_across_modules() -> None:
    class Other(Facade):
        parent: ParentService

    async with (
        Module(Catalog, Settings(label="catalog")) as catalog,
        Module(Other, Settings(label="other")) as other,
    ):
        assert (await catalog.parent.child.read()).label == "catalog"
        assert (await other.parent.child.read()).label == "other"


async def test_nested_class_action_keeps_its_module_ownership() -> None:
    @action
    class UseCasesService:
        def __init__(self) -> None:
            self.read = ReadLabel()

    class Owner(Facade):
        use_cases: UseCasesService

    async with Module(Owner, Settings(label="owner")) as owner:
        read = owner.use_cases.read
        assert (await read(LabelSchema(label="value"))).label == "owner:value"
        owned_read = read

        class Other(Facade):
            read: ReadLabel = owned_read

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A nested action was exposed by another module")

    with pytest.raises(FastSproutError, match="activation is closed"):
        await read(LabelSchema(label="value"))


async def test_nested_dependency_group_uses_module_settings() -> None:
    @action
    class RootService:
        branch: ParentService = Depends()

    class Owner(Facade):
        root: RootService

    async with Module(Owner, Settings(label="owner")) as owner:
        child = owner.root.branch.child
        saved = child.read
        assert (await saved()).label == "owner"

    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved()


async def test_nested_dependency_class_action_uses_module_settings() -> None:
    @action
    class RootService:
        read: ReadLabel = Depends()

    class Owner(Facade):
        root: RootService

    async with Module(Owner, Settings(label="owner")) as owner:
        read = owner.root.read
        assert (await read(LabelSchema(label="value"))).label == "owner:value"

    with pytest.raises(FastSproutError, match="activation is closed"):
        await read(LabelSchema(label="value"))


async def test_nested_dependency_cannot_expose_another_modules_group() -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:

        def foreign() -> ChildService:
            return catalog.parent.child

        @action
        class RootService:
            child: ChildService = Depends(foreign)

        class Other(Facade):
            root: RootService

        async with Module(Other) as other:
            with pytest.raises(FastSproutError, match="already owned"):
                _ = other.root.child
        assert (await catalog.parent.child.read()).label == "catalog"


async def test_failed_nested_binding_releases_new_groups() -> None:
    first = ChildService()

    async with Module(Catalog, Settings(label="catalog")) as catalog:

        @action
        class CombinedService:
            def __init__(self) -> None:
                self.first = first
                self.nested = ParentService(catalog.parent.child)

        class Other(Facade):
            combined: CombinedService

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A nested group was exposed by another module")

        class Recovered(Facade):
            child: ChildService = first

        async with Module(Recovered, Settings(label="recovered")) as recovered:
            assert (await recovered.child.read()).label == "recovered"
        assert (await catalog.parent.child.read()).label == "catalog"


async def test_failed_late_binding_releases_only_new_groups() -> None:
    @action
    class MutableService:
        def __init__(self) -> None:
            self.first: ChildService | None = None
            self.read: ReadLabel | None = None
            self.nested: ParentService | None = None

    class Mutable(Facade):
        service: MutableService

    async with (
        Module(Catalog, Settings(label="catalog")) as catalog,
        Module(Mutable) as mutable,
    ):
        service = mutable.service
        first = ChildService()
        read = ReadLabel()
        service.first = first
        service.read = read
        service.nested = ParentService(catalog.parent.child)

        with pytest.raises(FastSproutError, match="already owned"):
            _ = mutable.service

        class Recovery(Facade):
            child: ChildService = first
            action: ReadLabel = read

        async with Module(Recovery, Settings(label="recovered")) as recovered:
            assert (await recovered.child.read()).label == "recovered"
            assert (
                await recovered.action(LabelSchema(label="value"))
            ).label == "recovered:value"
        assert (await catalog.parent.child.read()).label == "catalog"


async def test_cyclic_group_references_do_not_recurse_forever() -> None:
    @action
    class LoopService:
        def __init__(self) -> None:
            self.loop = self

        @action
        async def read(self, settings: Settings = Depends()) -> LabelSchema:
            return LabelSchema(label=settings.label)

    class Loop(Facade):
        service: LoopService

    async with Module(Loop, Settings(label="loop")) as facade:
        assert facade.service.loop is facade.service
        assert (await facade.service.loop.read()).label == "loop"
