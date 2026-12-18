"""Actions keep Python 3.14 annotations deferred until invocation."""

import asyncio
import sys
from collections.abc import Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import sleep
from typing import Annotated, Protocol, cast

import pytest

from fastsprout.actions import action
from fastsprout.actions.action import FunctionAction
from fastsprout.core import BaseSchema


class PricesServiceable(Protocol):
    async def calculate(self, request: BaseSchema) -> BaseSchema: ...


async def test_action_respects_a_text_signature() -> None:
    async def calculate(self: BaseSchema) -> BaseSchema:
        return self

    vars(calculate)["__text_signature__"] = "(request)"
    decorated = action(calculate)
    assert type(decorated) is FunctionAction
    request = BaseSchema()
    assert await decorated(request) is request


@pytest.mark.skipif(sys.version_info < (3, 14), reason="Deferred annotations")
async def test_action_and_method_accept_a_later_type() -> None:
    calls: list[str] = []

    def metadata() -> str:
        calls.append("evaluated")
        sleep(0.05)
        return "request"

    namespace = {
        "action": action,
        "BaseSchema": BaseSchema,
        "Annotated": Annotated,
        "metadata": metadata,
    }
    exec(
        compile(
            "class RequestSchema(BaseSchema):\n"
            "    value: int\n"
            "@action\n"
            "async def calculate(request: Annotated[RequestSchema, metadata()]) -> LaterSchema:\n"
            "    return LaterSchema(value=request.value)\n"
            "class PricesService:\n"
            "    @action\n"
            "    async def calculate(self, request: Annotated[RequestSchema, metadata()]) -> LaterSchema:\n"
            "        return LaterSchema(value=request.value)\n",
            "<deferred actions>",
            "exec",
            dont_inherit=True,
        ),
        namespace,
    )
    assert calls == []
    exec(
        compile(
            "class LaterSchema(BaseSchema):\n    value: int\n",
            "<later schema>",
            "exec",
            dont_inherit=True,
        ),
        namespace,
    )
    request_type = cast(type[BaseSchema], namespace["RequestSchema"])
    calculate = cast(
        Callable[[BaseSchema], Coroutine[object, object, BaseSchema]],
        namespace["calculate"],
    )
    service_type = cast(type[PricesServiceable], namespace["PricesService"])
    request = request_type(value=3)
    start = Barrier(2)

    def call() -> BaseSchema:
        start.wait(timeout=2)
        return asyncio.run(calculate(request))

    with ThreadPoolExecutor(max_workers=2) as pool:
        first_future = pool.submit(call)
        repeated_future = pool.submit(call)
        first = first_future.result(timeout=3)
        repeated = repeated_future.result(timeout=3)
    second = await service_type().calculate(request)
    assert vars(first)["value"] == vars(repeated)["value"] == 3
    assert vars(second)["value"] == 3
    assert calls == ["evaluated", "evaluated"]


@pytest.mark.skipif(sys.version_info < (3, 14), reason="Deferred annotations")
@pytest.mark.parametrize(
    "parameters", ["", "*, count: int = 5", "*args: object, **kwargs: object"]
)
async def test_action_without_positional_parameters_accepts_a_later_result_type(
    parameters: str,
) -> None:
    calls: list[str] = []

    def metadata() -> str:
        calls.append("evaluated")
        return "result"

    namespace = {
        "action": action,
        "BaseSchema": BaseSchema,
        "Annotated": Annotated,
        "metadata": metadata,
    }
    exec(
        compile(
            "@action\n"
            f"async def load({parameters}) -> Annotated[LaterSchema, metadata()]:\n"
            "    return LaterSchema(value=5)\n",
            "<deferred result>",
            "exec",
            dont_inherit=True,
        ),
        namespace,
    )
    assert calls == []
    exec(
        compile(
            "class LaterSchema(BaseSchema):\n    value: int\n",
            "<later schema>",
            "exec",
            dont_inherit=True,
        ),
        namespace,
    )
    load = cast(
        Callable[[], Coroutine[object, object, BaseSchema]], namespace["load"]
    )
    assert vars(await load())["value"] == 5
    assert calls == ["evaluated"]
