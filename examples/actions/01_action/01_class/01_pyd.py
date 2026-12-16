"""Create a hero with a class action and a BaseSchema contract.
The class stays directly awaitable, and the result has the concrete HeroOut type."""

import asyncio
from typing import assert_type

from fastsprout.actions import Action
from fastsprout.core import BaseSchema, Field


class HeroInSchema(BaseSchema):
    name: Field[str]


class HeroOutSchema(BaseSchema):
    name: Field[str]


class CreateHero(Action[HeroInSchema, HeroOutSchema]):
    async def __call__(self, payload: HeroInSchema) -> HeroOutSchema:
        return HeroOutSchema(name=payload.name)


async def main() -> None:
    hero = await CreateHero()(HeroInSchema(name="Batman"))

    assert_type(hero, HeroOutSchema)
    print("HeroOut:", hero)


if __name__ == "__main__":
    asyncio.run(main())
