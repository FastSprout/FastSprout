"""Slotted action groups use their module's lifetime and settings."""

import gc
from weakref import ref

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

PRIVATE_SERVICE = "_service"


class LabelSchema(BaseSchema):
    label: str


def test_action_adds_weakrefs_to_slotted_classes() -> None:
    # given
    class Base:
        __slots__ = ()

        def describe(self) -> str:
            return "base"

    class Catalog(Base):
        __slots__ = ()

        def describe(self) -> str:
            return f"{super().describe()} catalog"

    # when
    decorated = action(Catalog)

    # then
    assert decorated is not Catalog
    instance = decorated()
    assert type(instance) is decorated
    assert isinstance(instance, Catalog)
    assert ref(instance)() is instance
    assert instance.describe() == "base catalog"
    assert not hasattr(instance, "__dict__")
    assert (
        decorated.__name__,
        decorated.__qualname__,
        decorated.__module__,
    ) == (
        Catalog.__name__,
        Catalog.__qualname__,
        Catalog.__module__,
    )


def test_action_keeps_already_weakrefable_class() -> None:
    class Catalog:
        __slots__ = ("__weakref__",)

    assert action(Catalog) is Catalog


def test_action_does_not_repeat_subclass_hooks() -> None:
    # given
    labels: list[str] = []

    class Base:
        __slots__ = ()

        def __init_subclass__(cls, *, label: str) -> None:
            super().__init_subclass__()
            labels.append(label)

    @action
    class CatalogService(Base, label="catalog"):
        __slots__ = ()

    # then
    assert labels == ["catalog"]

    class ChildService(CatalogService, label="child"):
        __slots__ = ()

    assert labels == ["catalog", "child"]
    assert isinstance(ChildService(), CatalogService)


@pytest.mark.parametrize("use_rest", [False, True])
async def test_slotted_group_uses_module_settings(use_rest: bool) -> None:
    class Settings(BaseSettings):
        label: str = "default"

    def get_label(settings: Settings = Depends()) -> LabelSchema:
        return LabelSchema(label=settings.label)

    class LabelsService:
        __slots__ = ()

        @action
        async def read(
            self, label: LabelSchema = Depends(get_label)
        ) -> LabelSchema:
            return label

    service_type = rest(LabelsService) if use_rest else action(LabelsService)

    class Catalog(Facade):
        labels: LabelsService = service_type()

    async with Module(Catalog, Settings(label="catalog")) as catalog:
        labels = catalog.labels
        assert (await labels.read()).label == "catalog"

        class Other(Facade):
            same: LabelsService = labels

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A foreign group was re-exported")

    with pytest.raises(FastSproutError, match="activation is closed"):
        await labels.read()


async def test_slotted_rest_service_with_annotation_only_facade() -> None:
    class Settings(BaseSettings):
        label: str = "default"

    def get_label(settings: Settings = Depends()) -> LabelSchema:
        return LabelSchema(label=settings.label)

    @rest
    class LabelsService:
        __slots__ = ()

        @rest.query
        async def read(
            self, label: LabelSchema = Depends(get_label)
        ) -> LabelSchema:
            return label

    class Catalog(Facade):
        labels: LabelsService

    api = Rest()
    api.include(Module(Catalog, Settings(label="catalog")))
    async with TestRest(api.asgi(Boot(api))) as client:
        spec = (await client.get("/api/catalog/v0/openapi.json")).json()
        response = await client.get("/api/catalog/v0/labels")

    assert response.status_code == 200
    assert response.json() == {"label": "catalog"}
    assert set(spec["paths"]) == {"/labels"}


async def test_failed_activation_releases_a_slotted_group() -> None:
    @action
    class LabelsService:
        __slots__ = ()

        @action
        async def read(self) -> LabelSchema:
            return LabelSchema(label="label")

    first_group, owned = LabelsService(), LabelsService()

    class Owner(Facade):
        labels: LabelsService = owned

    class Invalid(Facade):
        first: LabelsService = first_group
        second: LabelsService = owned

    class Recovered(Facade):
        labels: LabelsService = first_group

    async with Module(Owner):
        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Invalid):
                pytest.fail("A foreign group was re-exported")
        async with Module(Recovered) as recovered:
            assert (await recovered.labels.read()).label == "label"


async def test_resurrected_slotted_group_remains_closed() -> None:
    @action
    class LabelsService:
        __slots__ = ()

        def __del__(self) -> None:
            resurrected.append(self)

        @action
        async def read(self) -> LabelSchema:
            return LabelSchema(label="label")

    resurrected: list[LabelsService] = []

    class Catalog(Facade):
        labels: LabelsService

    async with Module(Catalog) as catalog:
        reference = ref(catalog.labels)
    del catalog
    gc.collect()

    assert len(resurrected) == 1
    with pytest.raises(FastSproutError, match="activation is closed"):
        await resurrected[0].read()

    resurrected.clear()
    gc.collect()
    assert reference() is None


async def test_unadapted_group_reports_missing_weakrefs() -> None:
    class LabelsService:
        __slots__ = ()

        @action
        async def read(self) -> LabelSchema:
            return LabelSchema(label="label")

    action(LabelsService)
    group = LabelsService()

    class PrivateCatalog(Facade):
        def __init__(self) -> None:
            setattr(self, PRIVATE_SERVICE, group)

    async with Module(PrivateCatalog) as catalog:
        assert getattr(catalog, PRIVATE_SERVICE) is group

    class StructuralCatalog:
        def __init__(self) -> None:
            setattr(self, PRIVATE_SERVICE, group)

        @classmethod
        def __help__(cls) -> str:
            return "StructuralCatalog"

    async with Module(StructuralCatalog) as structural:
        assert getattr(structural, PRIVATE_SERVICE) is group

    class PublicCatalog(Facade):
        labels: LabelsService = group

    with pytest.raises(
        FastSproutError, match="group does not support weak references"
    ):
        async with Module(PublicCatalog):
            pytest.fail("A group without weak references was accepted")
