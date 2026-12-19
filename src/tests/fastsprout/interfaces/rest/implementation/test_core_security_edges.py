"""Security provider edge cases and native schema dependencies."""

from inspect import Parameter, signature
from typing import Annotated

import pytest
from fastapi import Depends as NativeDepends
from fastapi.security import HTTPBasic, HTTPBasicCredentials

import fastsprout.interfaces.rest.implementation.core_security as core_security
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.core.depends.marker import FastSproutDepends
from fastsprout.interfaces.rest import Rest, Security, rest
from fastsprout.interfaces.rest.implementation.providers import (
    core_safe,
    native_security,
)
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class InputSchema(BaseSchema):
    value: int


class OutputSchema(BaseSchema):
    value: int


@rest.get("/schema")
async def schema_input(
    value: Annotated[InputSchema, NativeDepends()],
) -> OutputSchema:
    return OutputSchema(value=value.value)


class SchemaFacade(Facade): ...


@pytest.mark.asyncio
async def test_native_schema_dependency_is_accepted() -> None:
    api = Rest()
    api.include(Module(SchemaFacade))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/schema/v0/schema?value=42")
    assert response.json() == {"value": 42}


def test_security_scheme_and_uninspectable_provider() -> None:
    assert native_security(HTTPBasic())
    assert not core_safe(int, None)
    assert core_security.adapt_core_security(int, None) is int


def test_unresolved_and_unchanged_dependencies_are_preserved() -> None:
    marker = FastSproutDepends()
    unresolved = Parameter("value", Parameter.KEYWORD_ONLY, default=marker)
    assert (
        core_security.adapt_core_parameter(
            unresolved, marker, None, None, (), frozenset(), None
        )
        is unresolved
    )

    def value() -> int:
        return 1

    parameter = Parameter(
        "value", Parameter.KEYWORD_ONLY, default=NativeDepends(value)
    )
    assert (
        core_security.adapt_security_parameter(
            parameter, None, (), frozenset(), None
        )
        is parameter
    )


def test_circular_provider_is_rejected() -> None:
    basic = HTTPBasic()

    async def guarded(
        credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    ) -> str:
        return credentials.username

    original = signature(guarded)
    recursive = Parameter(
        "recursive",
        Parameter.KEYWORD_ONLY,
        annotation=str,
        default=NativeDepends(guarded),
    )
    vars(guarded)["__signature__"] = original.replace(
        parameters=[*original.parameters.values(), recursive]
    )
    assert not core_safe(guarded, None)
    with pytest.raises(
        FastSproutError, match="Circular REST security dependency"
    ):
        core_security.adapt_core_security(guarded, None)

    def recursive_core() -> None: ...

    vars(recursive_core)["__signature__"] = signature(recursive_core).replace(
        parameters=[
            Parameter(
                "value",
                Parameter.KEYWORD_ONLY,
                default=FastSproutDepends(dependency=recursive_core),
            )
        ]
    )
    assert not core_safe(recursive_core, None)
