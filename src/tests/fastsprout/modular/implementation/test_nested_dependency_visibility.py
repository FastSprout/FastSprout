"""Dependency fields retain module ownership without exporting private groups."""

import pytest

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
from fastsprout.modular import Facade, Module

from .test_nested_group_ownership import (
    Catalog,
    ChildService,
    LabelSchema,
    ParentService,
    ReadLabel,
    Settings,
)

FOREIGN = "_foreign"
LOCAL = "_local"
OPERATION = "_operation"
INTERNAL = "_internal"


async def test_nested_dependencies_are_bound_inside_action_invocations() -> (
    None
):
    @action
    class RootService:
        branch: ParentService = Depends()
        operation: ReadLabel = Depends()

        @action
        async def read(self, request: LabelSchema) -> LabelSchema:
            child = await self.branch.child.read()
            result = await self.operation(request)
            return LabelSchema(label=f"{child.label}:{result.label}")

    class Owner(Facade):
        root: RootService

    async with Module(Owner, Settings(label="owner")) as owner:
        result = await owner.root.read(LabelSchema(label="value"))
        assert result.label == "owner:owner:value"


async def test_private_dependency_keeps_foreign_owner() -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:

        def foreign() -> ChildService:
            return catalog.parent.child

        class RootService:
            @action
            async def read(self) -> LabelSchema:
                foreign_group = getattr(self, FOREIGN)
                local_group = getattr(self, LOCAL)
                operation = getattr(self, OPERATION)
                assert isinstance(foreign_group, ChildService)
                assert isinstance(local_group, ParentService)
                assert isinstance(operation, ReadLabel)
                first = await foreign_group.read()
                second = await local_group.child.read()
                third = await operation(LabelSchema(label="value"))
                return LabelSchema(
                    label=f"{first.label}:{second.label}:{third.label}"
                )

        setattr(RootService, FOREIGN, Depends(foreign))
        setattr(RootService, LOCAL, Depends(ParentService))
        setattr(RootService, OPERATION, Depends(ReadLabel))
        root_type = action(RootService)

        class Other(Facade):
            root: RootService = Depends(root_type)

        async with Module(Other, Settings(label="other")) as other:
            assert (
                await other.root.read()
            ).label == "catalog:other:other:value"
            local = getattr(other.root, LOCAL)
            saved_action = getattr(other.root, OPERATION)
            assert isinstance(local, ParentService)
            assert isinstance(saved_action, ReadLabel)
            saved = local.child.read

        with pytest.raises(FastSproutError, match="activation is closed"):
            await saved()
        with pytest.raises(FastSproutError, match="activation is closed"):
            await saved_action(LabelSchema(label="value"))
        assert (await catalog.parent.child.read()).label == "catalog"


async def test_private_group_can_use_a_foreign_group_internally() -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:

        @action
        class InternalService:
            def __init__(self) -> None:
                self.foreign = catalog.parent.child
                self.local = ChildService()
                self.operation = ReadLabel()
                self.alias = self.operation

        def provide() -> InternalService:
            return InternalService()

        class RootService:
            @action
            async def read(self) -> LabelSchema:
                internal = getattr(self, INTERNAL)
                assert isinstance(internal, InternalService)
                first = await internal.foreign.read()
                second = await internal.local.read()
                third = await internal.alias(LabelSchema(label="value"))
                return LabelSchema(
                    label=f"{first.label}:{second.label}:{third.label}"
                )

        setattr(RootService, INTERNAL, Depends(provide))
        root_type = action(RootService)

        class Other(Facade):
            root: RootService = Depends(root_type)

        async with Module(Other, Settings(label="other")) as other:
            assert (
                await other.root.read()
            ).label == "catalog:other:other:value"

        assert (await catalog.parent.child.read()).label == "catalog"
