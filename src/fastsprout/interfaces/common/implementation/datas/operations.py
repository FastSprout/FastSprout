"""Public DataS operations and their input schemas."""

from typing import NamedTuple

from fastsprout.actions.service.datas.types import DataSOperation

__all__ = ["OPERATIONS", "CrudOperation"]


class CrudOperation(NamedTuple):
    operation: DataSOperation
    item: bool = False
    schema: str | None = None


OPERATIONS = (
    CrudOperation("list"),
    CrudOperation("create", schema="create_schema"),
    CrudOperation("get", item=True),
    CrudOperation("bulk_update", schema="update_schema"),
    CrudOperation("update", True, "update_schema"),
    CrudOperation("bulk_patch", schema="patch_schema"),
    CrudOperation("patch", True, "patch_schema"),
    CrudOperation("bulk_create", schema="create_schema"),
    CrudOperation("bulk_upsert", schema="entity"),
    CrudOperation("bulk_delete"),
    CrudOperation("delete", item=True),
)
