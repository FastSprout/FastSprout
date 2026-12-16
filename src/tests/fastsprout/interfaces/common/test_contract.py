from collections.abc import AsyncGenerator, AsyncIterator, Callable, Iterable
from functools import partial
from inspect import Signature, signature
from typing import Annotated, get_type_hints

import pytest
from pydantic import TypeAdapter

from fastsprout.actions import Action, action
from fastsprout.core import Depends, Schema
from fastsprout.interfaces.common import (
    ActionGroup,
    BoundAction,
    Operation,
    bindings,
    operation,
)
from fastsprout.interfaces.common.implementation.contract import (
    action_contract,
    publish_signature,
    stream_item_type,
)


class ContractValue:
    pass


@operation(Operation.QUERY)
@action
async def lookup(
    resource_id: int, limit: int = 1, internal: int = Depends()
) -> int:
    return resource_id + limit + internal


@pytest.mark.parametrize(
    "group_name", ["ResourceCatalog", "ResourceCatalogService"]
)
def test_common_contract_does_not_depend_on_an_adapter(group_name: str) -> None:
    # given
    groups = (ActionGroup(group_name, 2, 1),)
    bound = BoundAction(
        lookup, "lookup_record", groups, tuple(bindings(lookup))
    )

    # when
    contract = action_contract(bound)

    # then
    assert contract.hierarchy == ("resource-catalog", "lookup-record")
    assert contract.name == "lookup_record"
    assert contract.operation is Operation.QUERY
    assert contract.key is contract.signature.parameters["resource_id"]
    assert tuple(contract.signature.parameters) == ("resource_id", "limit")
    assert contract.stream_item is None


def test_custom_signature_resolves_generic_type_parameters() -> None:
    def generic[T](value: T) -> T:
        return value

    native = signature(generic)
    parameter = native.parameters["value"].replace(annotation="T")
    vars(generic)["__signature__"] = native.replace(
        parameters=[parameter], return_annotation="T"
    )
    contract = action_contract(BoundAction(generic, "generic", (), ()))
    expected = generic.__type_params__[0]
    assert contract.signature.parameters["value"].annotation is expected
    assert contract.signature.return_annotation is expected


def test_custom_signature_can_remove_annotations() -> None:
    def original(value: int) -> int:
        return value

    native = signature(original)
    parameter = native.parameters["value"].replace(annotation=Signature.empty)
    vars(original)["__signature__"] = native.replace(
        parameters=[parameter], return_annotation=Signature.empty
    )
    contract = action_contract(BoundAction(original, "original", (), ()))
    assert contract.signature.parameters["value"].annotation is Signature.empty
    assert contract.signature.return_annotation is Signature.empty


@pytest.mark.parametrize("custom_signature", [False, True])
def test_partial_signature_resolves_original_globals(
    custom_signature: bool,
) -> None:
    def original(prefix: str, value: ContractValue) -> ContractValue:
        return value

    if custom_signature:
        native = signature(original)
        value = native.parameters["value"].replace(annotation="ContractValue")
        vars(original)["__signature__"] = native.replace(
            parameters=[native.parameters["prefix"], value],
            return_annotation="ContractValue",
        )
    bound = BoundAction(partial(original, "prefix"), "original", (), ())
    contract = action_contract(bound)
    assert contract.signature.parameters["value"].annotation is ContractValue
    assert contract.signature.return_annotation is ContractValue


def test_partial_of_builtin_does_not_inherit_partial_wrapper_docs() -> None:
    bound = BoundAction(partial(pow, 2), "power_of_two", (), ())
    assert action_contract(bound).description is None


async def updates() -> AsyncGenerator[int, None]:
    yield 1


async def empty_update() -> AsyncIterator[None]:
    yield None


def untyped_updates() -> object:
    yield 1


def iterable_updates() -> Iterable[str]:
    yield "ready"


def materialized_updates() -> Iterable[str]:
    return ["ready"]


type UpdateStream[T] = AsyncIterator[T]
type IntUpdates = UpdateStream[int]
type NestedUpdates[T] = UpdateStream[list[T]]


async def aliased_updates() -> IntUpdates:
    return updates()


def test_stream_item_type_preserves_nested_generic_alias() -> None:
    # given
    result = NestedUpdates[int]

    # when
    item = stream_item_type(aliased_updates, result)

    # then
    assert TypeAdapter(item).validate_python([1, 2]) == [1, 2]
    with pytest.raises(ValueError):
        TypeAdapter(item).validate_python(["invalid"])


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (updates, int),
        (empty_update, type(None)),
        (untyped_updates, Signature.empty),
        (iterable_updates, str),
        (materialized_updates, None),
        (aliased_updates, int),
    ],
)
def test_stream_item_type(
    source: Callable[..., object], expected: object
) -> None:
    # given
    result = get_type_hints(source).get("return", Signature.empty)

    # when
    item = stream_item_type(source, result)

    # then
    assert item is expected


@action
async def watch() -> Annotated[AsyncIterator[int], "updates"]:
    return updates()


def test_action_contract_reports_stream_item_and_retains_return_type() -> None:
    # given
    bound = BoundAction(watch, "watch", (), ())

    # when
    contract = action_contract(bound)

    # then
    assert contract.stream_item is int
    assert (
        contract.signature.return_annotation
        == Annotated[AsyncIterator[int], "updates"]
    )


def test_publish_signature_keeps_only_declared_annotations() -> None:
    # given
    def original(value: int, optional=1) -> str:
        return str(value + optional)

    def endpoint(*args: object, **kwargs: object) -> object:
        return args, kwargs

    declared = signature(original)

    # when
    publish_signature(endpoint, declared)

    # then
    assert signature(endpoint) == declared
    assert endpoint.__annotations__ == {"value": int, "return": str}


def test_wrapped_class_action_retains_its_contract() -> None:
    # given
    class Value(Schema):
        pass

    class Echo(Action[Value, Value]):
        async def __call__(self, value: Value) -> Value:
            return value

    echo = Echo()

    async def proxy(value: Value) -> Value:
        return await echo(value)

    vars(proxy)["__wrapped__"] = echo

    # when
    contract = action_contract(BoundAction(proxy, "echo", (), ()))

    # then
    assert tuple(contract.signature.parameters) == ("value",)
    assert contract.signature.return_annotation is Value


def test_contract_exposes_only_selected_dependencies() -> None:
    # given
    bound = BoundAction(lookup, "lookup", (), tuple(bindings(lookup)))

    # when
    contract = action_contract(bound, expose=lambda marker: True)

    # then
    assert tuple(contract.signature.parameters) == (
        "resource_id",
        "limit",
        "internal",
    )
    assert contract.key is contract.signature.parameters["resource_id"]


def test_nested_groups_keep_operation_name_without_a_key() -> None:
    # given
    groups = (
        ActionGroup("CatalogService", 1, 1),
        ActionGroup("PricesService", 1, 2),
    )
    bound = BoundAction(lookup, "lookup", groups, tuple(bindings(lookup)))

    # when
    contract = action_contract(bound)

    # then
    assert contract.hierarchy == ("catalog", "prices", "lookup")
    assert contract.key is None
