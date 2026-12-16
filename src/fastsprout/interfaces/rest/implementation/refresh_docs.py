"""Refresh inferred response documentation after native startup hooks."""

from collections.abc import Callable
from itertools import chain
from typing import Any, NamedTuple

from fastapi import FastAPI
from fastapi.routing import APIRoute

from .configuration import document_native_errors, documented_responses

__all__ = ["document_after_startup", "refresh_documentation"]


class ContainerSnapshot(NamedTuple):
    kind: type
    items: list[Any]


def copy_item(
    item: Any,
    seen: dict[int, ContainerSnapshot],
    pending: list[tuple[Any, ContainerSnapshot]],
) -> Any:
    if type(item) not in (dict, list, tuple):
        return item
    if id(item) not in seen:
        clone = ContainerSnapshot(type(item), [])
        seen[id(item)] = clone
        pending.append((item, clone))
    return seen[id(item)]


def snapshot(value: Any) -> Any:
    seen: dict[int, ContainerSnapshot] = {}
    pending: list[tuple[Any, ContainerSnapshot]] = []
    result = copy_item(value, seen, pending)
    while pending:
        original, clone = pending.pop()
        entries = (
            chain.from_iterable(original.items())
            if type(original) is dict
            else original
        )
        clone.items.extend(copy_item(item, seen, pending) for item in entries)
    return result


def comparable_pairs(left: Any, right: Any) -> list[tuple[Any, Any]] | None:
    if isinstance(right, ContainerSnapshot):
        if type(left) is not right.kind:
            return None
        values = (
            list(chain.from_iterable(left.items()))
            if type(left) is dict
            else list(left)
        )
        if len(values) != len(right.items):
            return None
        return list(zip(values, right.items, strict=True))
    if (
        type(left) is type(right)
        and type(left) in (str, bytes, int, float, bool, type(None))
        and left == right
    ):
        return []
    return None


def unchanged(value: object, original: object) -> bool:
    pending: list[tuple[Any, Any]] = [(value, original)]
    seen: set[tuple[int, int]] = set()
    while pending:
        left, right = pending.pop()
        pair = (id(left), id(right))
        if left is right or pair in seen:
            continue
        seen.add(pair)
        children = comparable_pairs(left, right)
        if children is None:
            return False
        pending.extend(children)
    return True


def document_after_startup(
    app: FastAPI,
    route: APIRoute,
    errors: Callable[[], set[int]],
    custom: dict[int | str, dict[str, object]],
    success: int,
) -> None:
    explicit = set(custom) | set(app.router.responses)
    generated = {
        key: snapshot(value)
        for key, value in route.responses.items()
        if key not in explicit
    }

    def refresh() -> None:
        nonlocal generated
        preserved = {
            key: value
            for key, value in route.responses.items()
            if key not in generated or not unchanged(value, generated[key])
        }
        inferred = documented_responses(
            app.router.responses, errors(), custom, success
        )
        route.responses.clear()
        route.responses.update(preserved)
        for code, response in inferred.items():
            route.responses.setdefault(code, response)
        inherit_response_fields(route)
        document_native_errors(route, success, app)
        generated = {
            key: snapshot(value)
            for key, value in route.responses.items()
            if key not in explicit and key not in preserved
        }

    vars(route)["_fastsprout_refresh_docs"] = refresh


def inherit_response_fields(route: APIRoute) -> None:
    for code in route.responses:
        if isinstance(code, int) and code not in route.response_fields:
            wildcard = f"{code // 100}XX"
            source = (
                wildcard if wildcard in route.response_fields else "default"
            )
            if source in route.response_fields:
                route.response_fields[code] = route.response_fields[source]


def refresh_documentation(app: FastAPI) -> None:
    for route in app.routes:
        refresh = vars(route).get("_fastsprout_refresh_docs")
        if callable(refresh):
            refresh()
    app.openapi_schema = None
