"""Bind groups returned by service properties to their owning module."""

from functools import cached_property

import pytest

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError, inject_depends
from fastsprout.modular import Facade, Module

from .test_nested_group_ownership import (
    Catalog,
    ChildService,
    LabelSchema,
    ReadLabel,
    Settings,
)


class PropertyParentBase:
    def __init__(self, child: ChildService | None = None) -> None:
        self.children = (child or ChildService(),)
        self.reads = 0


@action
class PropertyParentService(PropertyParentBase):
    @property
    def child(self) -> ChildService:
        self.reads += 1
        return self.children[0]


@action
class CachedPropertyParentService(PropertyParentBase):
    @cached_property
    def child(self) -> ChildService:
        self.reads += 1
        return self.children[0]


class CustomProperty(property): ...


@action
class CustomDescriptorParentService(PropertyParentService):
    @CustomProperty
    def child(self) -> ChildService:
        self.reads += 1
        return self.children[0]


@action
class CustomPropertyParentService(PropertyParentService):
    def __getattribute__(self, name: str) -> object:
        return super().__getattribute__(name)


@pytest.mark.parametrize(
    "parent_type",
    [
        PropertyParentService,
        CachedPropertyParentService,
        CustomDescriptorParentService,
        CustomPropertyParentService,
    ],
)
async def test_nested_property_group_keeps_identity_and_settings(
    parent_type: type[PropertyParentService]
    | type[CachedPropertyParentService],
) -> None:
    # given
    parent = parent_type()

    class Owner(Facade):
        service: PropertyParentService | CachedPropertyParentService = parent

    # when
    async with Module(Owner, Settings(label="owner")) as owner:
        assert parent.reads == 0
        child = owner.service.child
        saved = child.read

        # then
        assert child is parent.children[0]
        assert (await saved()).label == "owner"

    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved()


@pytest.mark.parametrize(
    "parent_type",
    [
        PropertyParentService,
        CachedPropertyParentService,
        CustomDescriptorParentService,
        CustomPropertyParentService,
    ],
)
async def test_nested_property_cannot_expose_another_modules_group(
    parent_type: type[PropertyParentService]
    | type[CachedPropertyParentService],
) -> None:
    # given
    async with Module(Catalog, Settings(label="catalog")) as catalog:
        child = catalog.parent.child
        parent = parent_type(child)

        class Other(Facade):
            service: PropertyParentService | CachedPropertyParentService = (
                parent
            )

        # when
        async with Module(Other) as other:
            # then
            with pytest.raises(FastSproutError, match="already owned"):
                _ = other.service.child
        assert (await child.read()).label == "catalog"


async def test_cached_group_read_before_activation_gets_module_settings() -> (
    None
):
    # given
    parent = CachedPropertyParentService()
    child = parent.child

    class Owner(Facade):
        service: CachedPropertyParentService = parent

    # when
    async with Module(Owner, Settings(label="owner")) as owner:
        # then
        assert owner.service.child is child
        assert parent.reads == 1
        assert (await child.read()).label == "owner"


async def test_unowned_property_remains_a_normal_python_property() -> None:
    # given
    parent = PropertyParentService()

    # when
    child = parent.child

    # then
    assert child is parent.children[0]
    assert (await child.read()).label == "default"


async def test_property_class_action_uses_its_module() -> None:
    # given
    @action
    class UseCasesService:
        @property
        def read(self) -> ReadLabel:
            return ReadLabel()

    class Owner(Facade):
        service: UseCasesService

    # when
    async with Module(Owner, Settings(label="owner")) as owner:
        read = owner.service.read

        # then
        assert (await read(LabelSchema(label="value"))).label == "owner:value"

    with pytest.raises(FastSproutError, match="activation is closed"):
        await read(LabelSchema(label="value"))


async def test_property_factory_uses_its_owning_module_settings() -> None:
    # given
    labels: list[str] = []

    @inject_depends
    def create_child(settings: Settings = Depends()) -> ChildService:
        labels.append(settings.label)
        return ChildService()

    @action
    class FactoryService:
        @property
        def title(self) -> str:
            return "Factory"

        @property
        def child(self) -> ChildService:
            return create_child()

    class Owner(Facade):
        service: FactoryService

    # when
    async with Module(Owner, Settings(label="owner")) as owner:
        service = owner.service
        child = service.child

        # then
        assert labels == ["owner"]
        assert (await child.read()).label == "owner"

    assert service.title == "Factory"
    with pytest.raises(FastSproutError, match="activation is closed"):
        _ = service.child
    assert labels == ["owner"]
