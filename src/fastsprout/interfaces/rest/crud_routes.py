"""Routes generated for enabled DataS operations."""

from http import HTTPMethod
from typing import NamedTuple

from fastsprout.actions.service.datas.types import DataSOperation

from .status import HttpStatus

__all__ = ["ROUTES", "CrudRoute"]


class CrudRoute(NamedTuple):
    operation: DataSOperation
    method: HTTPMethod
    item: bool
    schema: str | None = None
    status: HttpStatus | None = None
    suffix: str = ""


ROUTES = (
    CrudRoute("list", HTTPMethod.GET, False),
    CrudRoute(
        "create", HTTPMethod.POST, False, "create_schema", "HTTP_201_CREATED"
    ),
    CrudRoute("get", HTTPMethod.GET, True),
    CrudRoute(
        "bulk_update", HTTPMethod.PUT, False, "update_schema", suffix="/bulk"
    ),
    CrudRoute("update", HTTPMethod.PUT, True, "update_schema"),
    CrudRoute(
        "bulk_patch", HTTPMethod.PATCH, False, "patch_schema", suffix="/bulk"
    ),
    CrudRoute("patch", HTTPMethod.PATCH, True, "patch_schema"),
    CrudRoute(
        "bulk_create",
        HTTPMethod.POST,
        False,
        "create_schema",
        "HTTP_201_CREATED",
        "/bulk",
    ),
    CrudRoute(
        "bulk_upsert", HTTPMethod.POST, False, "entity", suffix="/bulk/upsert"
    ),
    CrudRoute("bulk_delete", HTTPMethod.DELETE, False, suffix="/bulk"),
    CrudRoute("delete", HTTPMethod.DELETE, True, status="HTTP_204_NO_CONTENT"),
)
