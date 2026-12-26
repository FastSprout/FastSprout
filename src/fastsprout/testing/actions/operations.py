"""Identify the operation exercised by a DataS contract test."""

from fastsprout.actions.service.datas.types import (
    DATAS_OPERATIONS,
    DataSOperation,
)

__all__ = ["operation_for_test"]


def operation_for_test(name: str) -> DataSOperation | None:
    return max(
        (
            operation
            for operation in DATAS_OPERATIONS
            if name == f"test_{operation}"
            or name.startswith(f"test_{operation}_")
            or name.endswith(f"_{operation}")
            or name.endswith(f"_{operation}ed")
        ),
        key=len,
        default=None,
    )
