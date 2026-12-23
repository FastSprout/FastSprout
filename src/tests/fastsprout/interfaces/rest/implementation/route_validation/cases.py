"""Routes and facades used to check invalid REST declarations."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Header

from fastsprout.core import Depends
from fastsprout.interfaces.rest import rest
from fastsprout.modular import Facade, Module


@rest.get("/items/{item_id}")
async def find_by_id(item_id: int) -> int:
    return item_id


@rest.get("/items/{sku}")
async def find_by_sku(sku: str) -> str:
    return sku


class AmbiguousPaths(Facade):
    by_id: Callable[[int], Awaitable[int]] = find_by_id
    by_sku: Callable[[str], Awaitable[str]] = find_by_sku


@rest.get("/items/{item_id:int}")
async def find_numeric_item(item_id: int) -> int:
    return item_id


class AmbiguousOpenAPI(Facade):
    by_id: Callable[[int], Awaitable[int]] = find_numeric_item
    by_sku: Callable[[str], Awaitable[str]] = find_by_sku


@rest.get("/items/{item_id:unknown}")
async def unknown_converter(item_id: int) -> int:
    return item_id


class UnknownConverter(Facade):
    item: Callable[[int], Awaitable[int]] = unknown_converter


@rest.get("/items/{item_id}/{item_id}")
async def repeated_parameter(item_id: int) -> int:
    return item_id


class RepeatedParameter(Facade):
    item: Callable[[int], Awaitable[int]] = repeated_parameter


@rest.query
async def duplicate_query() -> bool:
    return True


duplicate_query = rest.query(duplicate_query)


class DuplicateQuery(Facade):
    items: Callable[[], Awaitable[bool]] = duplicate_query


@rest.query
async def shifted_position(
    key: Annotated[int, Depends()], item_id: int, /
) -> int:
    return item_id + key


class ShiftedPosition(Facade):
    item: Callable[[int, int], Awaitable[int]] = shifted_position


@rest.get("items")
async def relative_path() -> bool:
    return True


class RelativePath(Facade):
    items: Callable[[], Awaitable[bool]] = relative_path


@rest.get("/items/{item_id}")
async def missing_path_parameter() -> bool:
    return True


class MissingPathParameter(Facade):
    items: Callable[[], Awaitable[bool]] = missing_path_parameter


@rest.query
async def variadic_action(*values: int) -> int:
    return sum(values)


class VariadicAction(Facade):
    items: Callable[..., Awaitable[int]] = variadic_action


@rest.delete("/item", status_code="HTTP_204_NO_CONTENT")
async def no_content_with_body() -> str:
    return "deleted"


class NoContentWithBody(Facade):
    item: Callable[[], Awaitable[str]] = no_content_with_body


@rest.get("/items/{item_id}")
async def header_in_http_path(item_id: Annotated[str, Header()]) -> str:
    return item_id


class HeaderInHttpPath(Facade):
    item: Callable[[str], Awaitable[str]] = header_in_http_path


@rest.websocket("/items/{item_id}")
async def header_in_websocket_path(item_id: Annotated[str, Header()]) -> str:
    return item_id


class HeaderInWebSocketPath(Facade):
    item: Callable[[str], Awaitable[str]] = header_in_websocket_path


class UnsupportedResult:
    pass


@rest.query
async def invalid_result_type() -> UnsupportedResult:
    return UnsupportedResult()


class InvalidResultType(Facade):
    item: Callable[[], Awaitable[UnsupportedResult]] = invalid_result_type


ambiguous_paths_module = Module(AmbiguousPaths)
ambiguous_openapi_module = Module(AmbiguousOpenAPI)
unknown_converter_module = Module(UnknownConverter)
repeated_parameter_module = Module(RepeatedParameter)
duplicate_query_module = Module(DuplicateQuery)
shifted_position_module = Module(ShiftedPosition)
relative_path_module = Module(RelativePath)
missing_path_parameter_module = Module(MissingPathParameter)
variadic_action_module = Module(VariadicAction)
no_content_module = Module(NoContentWithBody)
http_header_module = Module(HeaderInHttpPath)
websocket_header_module = Module(HeaderInWebSocketPath)
invalid_result_module = Module(InvalidResultType)
