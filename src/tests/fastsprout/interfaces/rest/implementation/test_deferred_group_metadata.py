"""Resolve action annotations once when a later type is not available yet."""

from __future__ import annotations

import sys
from types import ModuleType
from typing import TYPE_CHECKING, Annotated, no_type_check

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

if TYPE_CHECKING:

    class LaterSchema(BaseSchema):
        value: int

    class OtherSchema(BaseSchema): ...


calls: list[str] = []


def metadata() -> str:
    calls.append("evaluated")
    return "metadata"


def broken_metadata() -> str:
    calls.append("evaluated")
    raise ValueError("metadata failed")


class InputSchema(BaseSchema):
    value: int


def test_unresolved_later_type_does_not_repeat_metadata() -> None:
    calls.clear()

    @rest
    class CatalogService:
        @action
        async def calculate(
            self, request: Annotated[InputSchema, metadata()]
        ) -> LaterSchema:
            raise NotImplementedError

    assert calls == []


def test_unresolved_nested_type_does_not_repeat_metadata() -> None:
    calls.clear()

    @rest
    class CatalogService:
        @action
        async def calculate(
            self, request: Annotated[InputSchema, metadata()]
        ) -> list[LaterSchema]:
            raise NotImplementedError

    assert calls == []


def test_no_type_check_does_not_evaluate_metadata() -> None:
    calls.clear()

    @rest
    class CatalogService:
        @action
        @no_type_check
        async def calculate(
            self, request: Annotated[InputSchema, metadata()]
        ) -> list[LaterSchema]:
            raise NotImplementedError

    assert calls == []


def test_no_type_check_allows_unparseable_string_annotations() -> None:
    @no_type_check
    async def native_calculate(self: object) -> object:
        raise NotImplementedError

    native_calculate.__annotations__["return"] = "not valid!"

    @rest
    class CatalogService:
        calculate = action(native_calculate)


async def test_later_schema_is_resolved_for_a_rest_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls.clear()

    @rest
    class CatalogService:
        @action
        async def calculate(
            self, request: Annotated[InputSchema, metadata()]
        ) -> LaterSchema:
            return LaterSchema(value=request.value)

    assert calls == []
    monkeypatch.setitem(globals(), "LaterSchema", InputSchema)

    class Public(Facade):
        catalog: CatalogService = CatalogService()

    api = Rest()
    api.include(Module(Public))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.request(
            "POST", "/api/public/v0/catalog", json={"value": 3}
        )

    assert response.status_code == 200
    assert response.json() == {"value": 3}


async def test_metadata_errors_surface_when_rest_needs_the_annotation() -> None:
    calls.clear()

    @rest
    class CatalogService:
        @action
        async def calculate(
            self, request: Annotated[InputSchema, broken_metadata()]
        ) -> InputSchema:
            return request

    assert calls == []

    facade = type(
        "Catalog", (Facade,), {"__annotations__": {"catalog": CatalogService}}
    )
    api = Rest()
    api.include(Module(facade))
    with pytest.raises(FastSproutError, match="metadata failed") as error:
        async with TestRest(api.asgi(Boot(api))):
            pass
    assert isinstance(error.value.__cause__, ValueError)
    assert calls == ["evaluated"]


@pytest.mark.skipif(sys.version_info < (3, 14), reason="deferred annotations")
async def test_native_deferred_annotations_resolve_when_served(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls.clear()
    namespace = ModuleType("deferred_rest_service")
    namespace.__dict__.update(
        rest=rest,
        action=action,
        Annotated=Annotated,
        InputSchema=InputSchema,
        metadata=metadata,
        BaseSchema=BaseSchema,
    )
    monkeypatch.setitem(sys.modules, namespace.__name__, namespace)
    exec(
        compile(
            "@rest\n"
            "class CatalogService:\n"
            "    @action\n"
            "    async def calculate(self, request: Annotated[InputSchema, metadata()]) -> LaterSchema:\n"
            "        return LaterSchema(value=request.value)\n",
            "<deferred-rest>",
            "exec",
            dont_inherit=True,
        ),
        namespace.__dict__,
    )
    assert calls == []
    exec(
        compile(
            "class LaterSchema(BaseSchema):\n    value: int\n",
            "<deferred-rest>",
            "exec",
            dont_inherit=True,
        ),
        namespace.__dict__,
    )
    facade = type(
        "Catalog",
        (Facade,),
        {"__annotations__": {"catalog": namespace.CatalogService}},
    )
    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0",
    )
    api = Rest()
    api.include(Module(facade))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/catalog/v1/catalog", json={"value": 3}
        )

    assert response.status_code == 200
    assert response.json() == {"value": 3}
    assert calls == ["evaluated"]
