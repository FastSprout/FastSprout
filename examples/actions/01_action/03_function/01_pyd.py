"""Create a hero with a function action and BaseSchema input and output."""

import asyncio
from typing import assert_type

from fastsprout.actions import action
from fastsprout.core import BaseSchema, Field


class HeroInSchema(BaseSchema):
    name: Field[str]


class HeroOutSchema(BaseSchema):
    name: Field[str]


@action
async def create_hero(payload: HeroInSchema) -> HeroOutSchema:
    return HeroOutSchema(name=payload.name)


async def main() -> None:
    hero = await create_hero(HeroInSchema(name="Batman"))

    assert_type(hero, HeroOutSchema)
    print("HeroOut:", hero)


if __name__ == "__main__":
    asyncio.run(main())
