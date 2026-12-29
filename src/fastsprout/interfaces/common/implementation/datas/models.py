"""Pack DataS arguments for interfaces that accept one request model."""

from collections.abc import Callable
from inspect import Parameter, Signature
from typing import get_origin

from pydantic import BaseModel, create_model
from pydantic.alias_generators import to_pascal

from ...declaration import BoundAction
from ..contract import action_contract, publish_signature
from ..invocation import single_result
from .actions import CRUD_ACTION

__all__ = ["model_action"]


def model_action(action: BoundAction) -> BoundAction:
    if CRUD_ACTION not in action.bindings or action.name in {"list", "create"}:
        return action
    contract = action_contract(action)
    signature = contract.signature
    params = signature.parameters
    result = signature.return_annotation
    name = "".join(group.name for group in action.groups) + to_pascal(
        action.name
    )
    fields: dict[str, tuple[object, object]] = {
        key: (param.annotation, ...) for key, param in params.items()
    }
    build: Callable[..., type[BaseModel]] = create_model
    request = build(name + "Request", **fields)
    invoke = single_result(action, contract)
    response, field = bulk_response(name, result)

    async def call(request: BaseModel) -> object:
        value = await invoke(**{key: getattr(request, key) for key in params})
        if response is None:
            return value
        return response(**{field: value})

    publish_signature(
        call,
        Signature(
            [Parameter("request", Parameter.KEYWORD_ONLY, annotation=request)],
            return_annotation=response or result,
        ),
    )
    return action._replace(action=call)


def bulk_response(
    name: str, result: object
) -> tuple[type[BaseModel] | None, str]:
    if result is int:
        return create_model(name + "Response", count=(int, ...)), "count"
    if get_origin(result) is list:
        return create_model(name + "Response", items=(result, ...)), "items"
    return None, ""
