"""Return one typed greeting from a class action and an async function."""

import asyncio

from fastsprout.core.action import Actionable
from fastsprout.core.fields import Field
from fastsprout.core.schema import BaseSchema


class GreetInSchema(BaseSchema):
    name: Field[str]


class GreetOutSchema(BaseSchema):
    message: Field[str]


class Greet(Actionable[GreetInSchema, GreetOutSchema]):
    async def __call__(self, payload: GreetInSchema, /) -> GreetOutSchema:
        return GreetOutSchema(message=f"hello, {payload.name}")


async def greet(payload: GreetInSchema, /) -> GreetOutSchema:
    return GreetOutSchema(message=f"hello, {payload.name}")


async def main() -> None:
    payload = GreetInSchema(name="world")

    print(await Greet()(payload))
    print(await greet(payload))


if __name__ == "__main__":
    asyncio.run(main())
