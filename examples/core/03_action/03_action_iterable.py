"""Return greetings lazily from a class action or an async function.

Both callables satisfy IterableActionable. Awaiting either one returns a
synchronous iterable; each GreetOut is created only when the caller iterates.
"""

import asyncio
from typing import Iterable

from fastsprout.core.action import IterableActionable
from fastsprout.core.fields import Field
from fastsprout.core.schema import BaseSchema


class GreetBatchInSchema(BaseSchema):
    name: Field[str]
    times: Field[int]


class GreetOutSchema(BaseSchema):
    message: Field[str]


class GreetBatch(IterableActionable[GreetBatchInSchema, GreetOutSchema]):
    async def __call__(
        self, payload: GreetBatchInSchema, /
    ) -> Iterable[GreetOutSchema]:
        return (
            GreetOutSchema(message=f"hello, {payload.name} #{i}")
            for i in range(payload.times)
        )


async def greet_batch(
    payload: GreetBatchInSchema, /
) -> Iterable[GreetOutSchema]:
    return (
        GreetOutSchema(message=f"hello, {payload.name} #{i}")
        for i in range(payload.times)
    )


async def main() -> None:
    payload = GreetBatchInSchema(name="world", times=3)

    print([g.message for g in await GreetBatch()(payload)])
    print([g.message for g in await greet_batch(payload)])


if __name__ == "__main__":
    asyncio.run(main())
