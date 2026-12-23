"""Facade for versioned documentation tests."""

from collections.abc import Awaitable, Callable

from fastsprout.interfaces.rest import rest
from fastsprout.modular import Facade


@rest.query
async def check_catalog_health() -> bool:
    return True


class CatalogVersion(Facade):
    health: Callable[[], Awaitable[bool]] = check_catalog_health
