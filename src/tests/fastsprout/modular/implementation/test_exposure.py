"""Public actions carry lazily resolved package-version metadata."""

from importlib.metadata import Distribution
from pathlib import Path
from types import ModuleType

import pytest

import fastsprout.modular.implementation.exposure as exposure
from fastsprout.actions import action
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.core.depends import inject_depends
from fastsprout.interfaces.common import Operation, operation
from fastsprout.interfaces.common.declaration import OperationBinding
from fastsprout.modular import Facade


class PriceSchema(BaseSchema):
    amount: int


@action
async def price() -> PriceSchema:
    return PriceSchema(amount=12)


class Catalog(Facade):
    price = price


def major_version(distribution: Distribution | None = None) -> int | None:
    item = next(exposure.public_actions(Catalog(), Catalog, distribution))
    assert item.read_module_major is not None
    return item.read_module_major()


def test_public_group_action_keeps_only_explicit_operation_bindings() -> None:
    # given
    @action
    class PricesService:
        @staticmethod
        @operation(Operation.QUERY)
        @operation(Operation.QUERY)
        @action
        async def read() -> PriceSchema:
            return PriceSchema(amount=12)

    class Public(Facade):
        prices: PricesService = PricesService()

    # when
    (item,) = exposure.public_actions(Public(), Public, None)

    # then
    assert [
        binding.value
        for binding in item.bindings
        if isinstance(binding, OperationBinding)
    ] == [Operation.QUERY, Operation.QUERY]


def test_dependency_fields_can_expose_nested_groups() -> None:
    class ItemsBase:
        pass

    @action
    class ItemsService(ItemsBase):
        pass

    def provide_items() -> ItemsService:
        return ItemsService()

    def deferred() -> object:
        raise AssertionError

    deferred.__annotations__["return"] = "UnknownRequestType"

    @action
    class OrdersService:
        deferred_value: object = Depends(deferred)
        direct: ItemsService = Depends()
        provided: ItemsBase = Depends(provide_items)

    members = dict(exposure.members(OrdersService()))

    assert "deferred_value" not in members
    assert isinstance(members["direct"], ItemsService)
    assert isinstance(members["provided"], ItemsService)


@pytest.mark.parametrize("explicit", [False, True])
def test_dependency_class_can_construct_nested_group(explicit: bool) -> None:
    class ItemsFactory:
        def __new__(cls) -> "ItemsFactory":
            return object.__new__(ItemsService)

    @action
    class ItemsService(ItemsFactory):
        pass

    @action
    class OrdersService:
        items: ItemsFactory = Depends(ItemsFactory) if explicit else Depends()

    members = dict(exposure.members(OrdersService()))

    assert isinstance(members["items"], ItemsService)


@pytest.mark.parametrize("explicit", [False, True])
def test_class_dependency_override_can_expose_group(
    monkeypatch: pytest.MonkeyPatch, explicit: bool
) -> None:
    class ItemsBase:
        pass

    @action
    class ItemsService(ItemsBase):
        pass

    monkeypatch.setitem(
        inject_depends.dependency_overrides, ItemsBase, ItemsService
    )

    @action
    class OrdersService:
        items: ItemsBase = Depends(ItemsBase) if explicit else Depends()

    assert isinstance(
        dict(exposure.members(OrdersService()))["items"], ItemsService
    )


def test_in_memory_module_has_no_source_version() -> None:
    assert exposure.source_version(ModuleType("inventory")) is None


@pytest.mark.parametrize(
    ("contents", "major"),
    [(None, None), ('[project]\nversion = "2.5.1"\n', 2)],
)
def test_source_version_is_read_when_requested(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    contents: str | None,
    major: int | None,
) -> None:
    # given
    source = tmp_path / "package" / "facade.py"
    source.parent.mkdir()
    if contents is not None:
        (tmp_path / "pyproject.toml").write_text(contents)
    monkeypatch.setattr(exposure, "getfile", lambda _: str(source))

    # when
    result = major_version()

    # then
    assert result == major


@pytest.mark.parametrize(
    "contents",
    [
        "[project\n",
        "project = 3\n",
        "[project]\nversion = 5\n",
        '[project]\nversion = "invalid"\n',
    ],
)
def test_invalid_source_metadata_is_a_framework_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, contents: str
) -> None:
    # given
    source = tmp_path / "package" / "facade.py"
    source.parent.mkdir()
    (tmp_path / "pyproject.toml").write_text(contents)
    monkeypatch.setattr(exposure, "getfile", lambda _: str(source))

    # when
    with pytest.raises(FastSproutError) as error:
        major_version()

    # then
    assert "Invalid module" in str(error.value)


def test_installed_distribution_provides_its_version(tmp_path: Path) -> None:
    # given
    metadata = tmp_path / "catalog-3.1.dist-info"
    metadata.mkdir()
    (metadata / "METADATA").write_text("Name: catalog\nVersion: 3.1\n")
    distribution = Distribution.at(metadata)

    # when
    result = major_version(distribution)

    # then
    assert result == 3


def test_version_is_optional_for_facades_without_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    def no_source(_: object) -> str:
        raise OSError("no source")

    monkeypatch.setattr(exposure, "getfile", no_source)

    # when
    result = major_version()

    # then
    assert result is None
