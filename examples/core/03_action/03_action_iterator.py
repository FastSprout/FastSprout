"""Yield typed greetings from a class action and an async generator function."""

import asyncio
from typing import AsyncIterator

from fastsprout.core.action import IteratorActionable
from fastsprout.core.fields import Field
from fastsprout.core.schema import BaseSchema


class GreetBatchInSchema(BaseSchema):
    name: Field[str]
    times: Field[int]


class GreetOutSchema(BaseSchema):
    message: Field[str]


class GreetBatch(IteratorActionable[GreetBatchInSchema, GreetOutSchema]):
    async def __call__(
        self, payload: GreetBatchInSchema, /
    ) -> AsyncIterator[GreetOutSchema]:
        for i in range(payload.times):
            yield GreetOutSchema(message=f"hello, {payload.name} #{i}")


async def greet_batch(
    payload: GreetBatchInSchema, /
) -> AsyncIterator[GreetOutSchema]:
    for i in range(payload.times):
        yield GreetOutSchema(message=f"hello, {payload.name} #{i}")


async def main() -> None:
    payload = GreetBatchInSchema(name="world", times=3)

    print([g.message async for g in GreetBatch()(payload)])
    print([g.message async for g in greet_batch(payload)])


if __name__ == "__main__":
    asyncio.run(main())
