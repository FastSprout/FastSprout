"""Return a sequence of typed greetings from a class and an async function."""

import asyncio
from typing import Sequence

from fastsprout.core.action import SequenceActionable
from fastsprout.core.fields import Field
from fastsprout.core.schema import BaseSchema


class GreetBatchInSchema(BaseSchema):
    name: Field[str]
    times: Field[int]


class GreetOutSchema(BaseSchema):
    message: Field[str]


class GreetBatch(SequenceActionable[GreetBatchInSchema, GreetOutSchema]):
    async def __call__(
        self, payload: GreetBatchInSchema, /
    ) -> Sequence[GreetOutSchema]:
        return [
            GreetOutSchema(message=f"hello, {payload.name} #{i}")
            for i in range(payload.times)
        ]


async def greet_batch(
    payload: GreetBatchInSchema, /
) -> Sequence[GreetOutSchema]:
    return [
        GreetOutSchema(message=f"hello, {payload.name} #{i}")
        for i in range(payload.times)
    ]


async def main() -> None:
    payload = GreetBatchInSchema(name="world", times=3)

    print([g.message for g in await GreetBatch()(payload)])
    print([g.message for g in await greet_batch(payload)])


if __name__ == "__main__":
    asyncio.run(main())
