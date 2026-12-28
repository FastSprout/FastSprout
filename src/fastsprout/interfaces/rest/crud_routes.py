"""Map public DataS operations to HTTP routes."""

from http import HTTPMethod

from ..common import BoundAction
from ..common.implementation.contract import group_name
from .binding import RouteBinding
from .status import HttpStatus

__all__ = ["ROUTES", "crud_route"]

ROUTES: dict[str, tuple[HTTPMethod, str, HttpStatus | None]] = {
    "list": (HTTPMethod.GET, "", None),
    "create": (HTTPMethod.POST, "", "HTTP_201_CREATED"),
    "get": (HTTPMethod.GET, "/{id}", None),
    "update": (HTTPMethod.PUT, "/{id}", None),
    "patch": (HTTPMethod.PATCH, "/{id}", None),
    "delete": (HTTPMethod.DELETE, "/{id}", "HTTP_204_NO_CONTENT"),
    "bulk_update": (HTTPMethod.PUT, "/bulk", None),
    "bulk_patch": (HTTPMethod.PATCH, "/bulk", None),
    "bulk_create": (HTTPMethod.POST, "/bulk", "HTTP_201_CREATED"),
    "bulk_upsert": (HTTPMethod.POST, "/bulk/upsert", None),
    "bulk_delete": (HTTPMethod.DELETE, "/bulk", None),
}


def crud_route(action: BoundAction) -> RouteBinding:
    method, suffix, status = ROUTES[action.name]
    path = "/" + "/".join(
        group_name(group.name).replace("_", "-") for group in action.groups
    )
    responses: dict[int | str, dict[str, object]] | None = (
        {404: {"description": "Not found"}} if suffix == "/{id}" else None
    )
    return RouteBinding(
        method, path + suffix, status_code=status, responses=responses
    )
