"""Security provider edge cases and native schema dependencies."""

from inspect import Parameter, Signature, signature
from typing import Annotated

import pytest
from fastapi import Depends as NativeDepends
from fastapi.security import HTTPBasic, HTTPBasicCredentials

import fastsprout.interfaces.rest.implementation.core_security as core_security
import fastsprout.interfaces.rest.implementation.deferred_core as deferred_core
import fastsprout.interfaces.rest.implementation.nested_security as nested_security
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.core.depends.marker import (
    FastSproutDepends,
    class_method_dependencies,
)
from fastsprout.interfaces.common import Operation
from fastsprout.interfaces.common.implementation.contract import ActionContract
from fastsprout.interfaces.rest import Rest, Security, rest
from fastsprout.interfaces.rest.implementation.providers import (
    core_safe,
    native_security,
    provider_target,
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


def test_unresolved_and_colliding_dependency_names() -> None:
    def original() -> OutputSchema:
        return OutputSchema(value=1)

    invalid = Parameter(
        "value",
        Parameter.KEYWORD_ONLY,
        annotation=42,
        default=FastSproutDepends(),
    )
    assert deferred_core.configured_parameter(invalid, 42, None) is None
    native = Parameter("value", Parameter.KEYWORD_ONLY, annotation=OutputSchema)
    contract = ActionContract(
        "profile", None, Signature([native]), (), Operation.QUERY, None
    )
    dependency = Parameter(
        "value", Parameter.KEYWORD_ONLY, default=FastSproutDepends(original)
    )
    tag = deferred_core.configured_parameter(dependency, OutputSchema, None)
    assert tag is not None
    assert deferred_core.expose_existing(contract, "value", tag) is None
    names = {"__fastsprout_dependency_0"}
    assert deferred_core.hidden_name(0, names) == "__fastsprout_dependency_0_"

    def unknown_provider() -> None: ...

    vars(unknown_provider)["__signature__"] = Signature([invalid])
    assert not native_security(unknown_provider)


def test_callable_action_retains_dependency_annotations() -> None:
    def original() -> OutputSchema:
        return OutputSchema(value=1)

    class CallableAction:
        def __call__(
            self, value: Annotated[OutputSchema, Depends(original)]
        ) -> OutputSchema:
            return value

    contract = ActionContract(
        "profile", None, Signature(), (), Operation.QUERY, None
    )
    _, additions = deferred_core.deferred_parameters(
        CallableAction(), contract, None
    )
    assert len(additions) == 1
    assert additions[0].name == "value"


def test_deferred_parameters_preserve_unresolved_annotation() -> None:
    # given
    def action() -> None: ...

    action.__annotations__["return"] = "MissingType"
    contract = ActionContract(
        "profile", None, Signature(), (), Operation.QUERY, None
    )

    # when
    result, additions = deferred_core.deferred_parameters(
        action, contract, None
    )

    # then
    assert result is contract
    assert not additions


def test_uninspectable_nested_dependency_is_left_to_fastapi() -> None:
    parameter = Parameter(
        "value", Parameter.KEYWORD_ONLY, annotation=42, default=Depends()
    )
    assert (
        nested_security.track_core_parameter(parameter, parameter, object())
        is parameter
    )
    assert list(nested_security.core_roots(int)) == []
    marker = Security()
    assert nested_security.adapt_route_dependency(marker, object()) is marker


def test_cyclic_provider_wrapper_keeps_its_call_method() -> None:
    # given
    class RecursiveProvider:
        def __init__(self) -> None:
            self.__wrapped__ = self

        def __call__(self) -> None:
            pass

    provider = RecursiveProvider()

    # when
    target = provider_target(provider)

    # then
    assert target is RecursiveProvider.__call__
    assert class_method_dependencies(provider, object()) == ()
