"""Bind one request model to an action shared by network interfaces."""

from collections.abc import Awaitable, Callable, Iterator

from pydantic import BaseModel

from fastsprout.core import FastSproutError, TypeAdapter

from ..declaration import Binding, BoundAction
from ..groups import includes
from ..types import InterfaceName
from .contract import action_contract
from .datas.models import model_action
from .inputs import request_model
from .invocation import named_invocation, single_result

__all__ = ["Endpoint", "endpoints"]


class Endpoint:
    def __init__(self, action: BoundAction, *, streams: bool = False) -> None:
        action = model_action(action)
        contract = action_contract(action)
        self.action: BoundAction = action
        self.streaming: bool = contract.stream_item is not None
        self.output: object = (
            contract.stream_item
            if self.streaming
            else contract.signature.return_annotation
        )
        self.path: tuple[str, ...] = (
            action.module_name.replace("_", "-"),
            *contract.hierarchy,
        )
        self.description: str | None = contract.description
        self.model: type[BaseModel] | None = request_model(
            action, contract.signature
        )
        self.parameter: str = next(iter(contract.signature.parameters), "")
        self.invoke: Callable[..., Awaitable[object]] = (
            named_invocation if streams else single_result
        )(action, contract)
        self.response: TypeAdapter[object] = TypeAdapter[object](self.output)

    async def execute(self, request: object) -> object:
        values = {self.parameter: request} if self.model else {}
        return await self.invoke(**values)

    async def call(self, request: object) -> bytes:
        result = await self.execute(request)
        return self.response.dump_json(result, warnings="error")


def endpoints(
    actions: tuple[BoundAction, ...],
    binding: Binding,
    name: InterfaceName,
    *,
    streams: bool = False,
) -> Iterator[Endpoint]:
    seen: set[tuple[str, ...]] = set()
    for action in actions:
        if not includes(action, name, binding):
            continue
        endpoint = Endpoint(action, streams=streams)
        if endpoint.path in seen:
            raise FastSproutError(
                f"Duplicate action path: {'/'.join(endpoint.path)}"
            )
        seen.add(endpoint.path)
        yield endpoint
