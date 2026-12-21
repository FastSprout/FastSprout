"""Configure create schemas on data services."""

import pytest

from fastsprout.actions import DataS
from fastsprout.core import FastSproutError

from ...common import Record, RecordCreateSchema, RecordPatchSchema


def test_create_schema_inheritance_and_overrides() -> None:
    class RecordsService(DataS[Record]):
        config = DataS.options(
            create_schema=RecordCreateSchema, patch_schema=RecordPatchSchema
        )

    class InheritedService(RecordsService): ...

    class DisabledService(DataS[Record]):
        config = DataS.options(create_schema=None)

    configured = RecordsService()
    inherited = InheritedService()
    overridden = RecordsService(create=Record)
    disabled = RecordsService(create=None)
    disabled_by_config = DisabledService()

    assert (
        configured.create_schema
        is inherited.create_schema
        is RecordCreateSchema
    )
    assert configured.patch_schema is RecordPatchSchema
    assert overridden.create_schema is Record
    assert {"create", "bulk_create"} <= configured.operations
    assert not {"create", "bulk_create"} & disabled.operations
    assert not {"create", "bulk_create"} & disabled_by_config.operations


def test_create_schema_without_patch_schema() -> None:
    class RecordsService(DataS[Record]):
        config = DataS.options(create_schema=RecordCreateSchema)

    service = RecordsService()
    assert service.create_schema is RecordCreateSchema
    assert service.patch_schema is Record


@pytest.mark.parametrize("create_schema", [int, "invalid", 7])
def test_invalid_create_schema_is_rejected(
    create_schema: type[RecordCreateSchema],
) -> None:
    with pytest.raises(FastSproutError, match="create_schema must be"):
        DataS.options(create_schema=create_schema)


@pytest.mark.parametrize("invalid", [str, 7])
async def test_invalid_create_schema_on_service_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    invalid: object,
) -> None:
    service = DataS(Record)
    monkeypatch.setattr(service, "create_schema", invalid)
    with pytest.raises(FastSproutError, match="create_schema must be"):
        await service.create(Record(name="Book"))
