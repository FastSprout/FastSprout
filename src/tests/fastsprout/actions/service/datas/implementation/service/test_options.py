from collections.abc import Sequence

import pytest

from fastsprout.actions import DataS, Join, Page
from fastsprout.actions.service.datas.protocols.joinable import Joinable
from fastsprout.actions.service.datas.types import (
    DataSConfiguration,
    DataSOperation,
)
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.core.depends import DependsClass
from fastsprout.testing.core import then, when

from ...common import LimitedPage, Record
from .test_dependencies import CheckDelete


class ConfiguredRecordsService(DataS[Record]):
    config = DataS.options(
        chunk_size=2,
        dependencies=(Depends(CheckDelete()),),
        operations=frozenset({"get", "exists"}),
        page=LimitedPage[Record],
    )


class InheritedRecordsService(ConfiguredRecordsService): ...


class RecordPatchSchema(BaseSchema):
    value: str


@pytest.mark.parametrize("chunk_size", [0, -1, 1.5, True, "3"])
def test_invalid_chunk_size_is_rejected_at_configuration(
    chunk_size: int,
) -> None:
    # when
    with pytest.raises(FastSproutError) as options_error:
        DataS.options(chunk_size=chunk_size)
    with pytest.raises(FastSproutError) as service_error:
        DataS(Record, chunk_size=chunk_size)

    # then
    assert "chunk_size must be positive" in str(options_error.value)
    assert "chunk_size must be positive" in str(service_error.value)


@pytest.mark.parametrize(
    ("operations", "message"),
    [(frozenset({"unknown"}), "unknown"), (["get"], "must be a set")],
)
def test_invalid_operations_are_rejected_at_configuration(
    operations: frozenset[DataSOperation], message: str
) -> None:
    # given
    class RecordsService(DataS[Record]): ...

    RecordsService.operations = operations

    # when
    with pytest.raises(FastSproutError) as options_error:
        DataS.options(operations=operations)
    with pytest.raises(FastSproutError) as configuration_error:
        DataSConfiguration(operations=operations)
    with pytest.raises(FastSproutError) as service_error:
        DataS(Record, operations=operations)
    with pytest.raises(FastSproutError) as inherited_error:
        RecordsService()

    # then
    assert message in str(options_error.value)
    assert message in str(configuration_error.value)
    assert message in str(service_error.value)
    assert message in str(inherited_error.value)


@pytest.mark.parametrize("operations", [frozenset(), set()])
def test_empty_operations_are_allowed(
    operations: frozenset[DataSOperation],
) -> None:
    # when
    options: DataSConfiguration[Record] = DataS.options(operations=operations)
    service = DataS(Record, operations=operations)

    # then
    assert options.operations == service.operations == frozenset()


@pytest.mark.parametrize("dependencies", [[None], ["invalid"], 42])
def test_invalid_dependencies_are_rejected_at_configuration(
    dependencies: Sequence[DependsClass],
) -> None:
    # given
    class RecordsService(DataS[Record]): ...

    RecordsService.dependencies = dependencies

    # when
    with pytest.raises(FastSproutError) as options_error:
        DataS.options(dependencies=dependencies)
    with pytest.raises(FastSproutError) as configuration_error:
        DataSConfiguration(dependencies=dependencies)
    with pytest.raises(FastSproutError) as service_error:
        DataS(Record, dependencies=dependencies)
    with pytest.raises(FastSproutError) as inherited_error:
        RecordsService()

    # then
    assert all(
        "dependencies" in str(error.value)
        for error in (
            options_error,
            configuration_error,
            service_error,
            inherited_error,
        )
    )


@pytest.mark.parametrize("invalid_joins", [(None,), 42, ""])
def test_invalid_joins_are_rejected_at_configuration(
    invalid_joins: tuple[Joinable[Record], ...],
) -> None:
    # given
    class RecordsService(DataS[Record]):
        joins: tuple[Joinable[Record], ...] = invalid_joins

    # when
    with pytest.raises(FastSproutError) as options_error:
        DataS.options(joins=invalid_joins)
    with pytest.raises(FastSproutError) as configuration_error:
        DataSConfiguration(joins=invalid_joins)
    with pytest.raises(FastSproutError) as inherited_error:
        RecordsService()

    # then
    assert all(
        "joins" in str(error.value)
        for error in (options_error, configuration_error, inherited_error)
    )


def test_datas_options_accept_structural_joins() -> None:
    # given
    join = Join(Record.id, Record, name="record")

    class CustomJoin:
        name = join.name
        field = join.field
        target = join.target
        load = staticmethod(join.load)

    custom = CustomJoin()

    # when
    options: DataSConfiguration[Record] = DataS.options(joins=(custom,))

    class CustomRecordsService(DataS[Record]):
        config = options

    service = CustomRecordsService()

    # then
    assert options.joins == (custom,)
    assert service.joins == (custom,)


@pytest.mark.parametrize("page", [str, "invalid", Record])
def test_invalid_page_is_rejected_at_configuration(
    page: type[Page[Record]],
) -> None:
    # given
    class RecordsService(DataS[Record]):
        page_schema: type[Page[Record]] = page

    # when
    with pytest.raises(FastSproutError) as options_error:
        DataS.options(page=page)
    with pytest.raises(FastSproutError) as configuration_error:
        DataSConfiguration(page=page)
    with pytest.raises(FastSproutError) as service_error:
        DataS(Record, page=page)
    with pytest.raises(FastSproutError) as inherited_error:
        RecordsService()

    # then
    assert all(
        "Page subclass" in str(error.value)
        for error in (
            options_error,
            configuration_error,
            service_error,
            inherited_error,
        )
    )


class TestServiceOptions:
    @when("a configured service and its subclass are constructed")
    def configured_services(
        self,
    ) -> tuple[
        ConfiguredRecordsService,
        InheritedRecordsService,
        ConfiguredRecordsService,
    ]:
        return (
            ConfiguredRecordsService(),
            InheritedRecordsService(),
            ConfiguredRecordsService(
                chunk_size=3,
                dependencies=[],
                operations=frozenset({"count"}),
                page=Page[Record],
            ),
        )

    @then("class options are inherited and constructor options override them")
    def test_configured_service_options(
        self,
        configured_services: tuple[
            ConfiguredRecordsService,
            InheritedRecordsService,
            ConfiguredRecordsService,
        ],
    ) -> None:
        configured, inherited, overridden = configured_services
        for service in (configured, inherited):
            assert service.chunk_size == 2
            assert isinstance(service.dependencies[0].dependency, CheckDelete)
            assert service.operations == frozenset({"get", "exists"})
            assert service.page_schema is LimitedPage[Record]
        assert overridden.chunk_size == 3
        assert overridden.dependencies == []
        assert overridden.operations == frozenset({"count"})
        assert overridden.page_schema is Page[Record]


@pytest.mark.parametrize("patch_schema", [int, "invalid", 7])
def test_invalid_patch_schema_is_rejected(
    patch_schema: type[RecordPatchSchema],
) -> None:
    # when
    with pytest.raises(FastSproutError, match="patch_schema must be"):
        DataS.options(patch_schema=patch_schema)


def test_patch_schema_inheritance_and_overrides() -> None:
    # given
    class RecordsService(DataS[Record]):
        config = DataS.options(patch_schema=RecordPatchSchema)

    class InheritedService(RecordsService): ...

    # when
    configured = RecordsService()
    inherited = InheritedService()
    overridden = RecordsService(patch=Record)
    disabled = RecordsService(patch=None)

    class DisabledService(DataS[Record]):
        config = DataS.options(patch_schema=None)

    disabled_by_config = DisabledService()

    # then
    assert (
        configured.patch_schema is inherited.patch_schema is RecordPatchSchema
    )
    assert overridden.patch_schema is Record
    assert "patch" in configured.operations
    assert "patch" not in disabled.operations
    assert "bulk_patch" not in disabled.operations
    assert "patch" not in disabled_by_config.operations
