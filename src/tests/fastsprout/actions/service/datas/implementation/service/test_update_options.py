"""Configure update schemas on data services."""

import pytest

from fastsprout.actions import DataS
from fastsprout.actions.service.datas.implementation.update_configuration import (
    DataSUpdateConfiguration,
)
from fastsprout.core import FastSproutError

from ...common import (
    MemoryRecordEntity,
    Record,
    RecordCreateSchema,
    RecordPatchSchema,
    RecordUpdateSchema,
)


def test_update_schema_inheritance_and_overrides() -> None:
    # given
    class RecordsService(DataS[Record]):
        config = DataS.options(
            create_schema=RecordCreateSchema,
            update_schema=RecordUpdateSchema,
            patch_schema=RecordPatchSchema,
        )

    class InheritedService(RecordsService): ...

    class DisabledService(DataS[Record]):
        config = DataS.options(update_schema=None)

    # when
    configured = RecordsService()
    inherited = InheritedService()
    overridden = RecordsService(update=Record)
    disabled = RecordsService(update=None)
    disabled_by_config = DisabledService()

    # then
    assert (
        configured.update_schema
        is inherited.update_schema
        is RecordUpdateSchema
    )
    assert configured.create_schema is RecordCreateSchema
    assert configured.patch_schema is RecordPatchSchema
    assert isinstance(RecordsService.config, DataSUpdateConfiguration)
    assert RecordsService.config.create_type is RecordCreateSchema
    assert RecordsService.config.patch_type is RecordPatchSchema
    assert overridden.update_schema is Record
    assert not {"update", "bulk_update"} & disabled.operations
    assert not {"update", "bulk_update"} & disabled_by_config.operations


def test_update_schema_without_other_schemas() -> None:
    # given
    class RecordsService(DataS[Record]):
        config = DataS.options(update_schema=RecordUpdateSchema)

    # when
    service = RecordsService()

    # then
    assert service.update_schema is RecordUpdateSchema
    assert service.create_schema is service.patch_schema is Record
    assert isinstance(RecordsService.config, DataSUpdateConfiguration)
    with pytest.raises(FastSproutError, match="No create schema"):
        _ = RecordsService.config.create_type
    with pytest.raises(FastSproutError, match="No patch schema"):
        _ = RecordsService.config.patch_type


def test_update_options_accept_non_sql_entities() -> None:
    # given
    class RecordsService(DataS[MemoryRecordEntity]):
        config = DataS.options(
            create_schema=MemoryRecordEntity,
            update_schema=MemoryRecordEntity,
            patch_schema=MemoryRecordEntity,
        )

    # when
    service = RecordsService()

    # then
    assert service.update_schema is MemoryRecordEntity
    assert service.create_schema is MemoryRecordEntity
    assert service.patch_schema is MemoryRecordEntity


@pytest.mark.parametrize("update_schema", [int, "invalid", 7])
def test_invalid_update_schema_is_rejected(
    update_schema: type[RecordUpdateSchema],
) -> None:
    with pytest.raises(FastSproutError, match="update_schema must be"):
        DataS.options(update_schema=update_schema)
