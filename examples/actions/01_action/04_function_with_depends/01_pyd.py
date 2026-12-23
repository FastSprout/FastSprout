"""Inject HeroPower into a function action that uses BaseSchema objects."""

import asyncio
from typing import assert_type

from fastsprout.actions import action
from fastsprout.core import BaseSchema, Depends, Field


class HeroInSchema(BaseSchema):
    name: Field[str]


class HeroPowerSchema(BaseSchema):
    value: Field[str] = Field(default="Money")


class HeroOutSchema(BaseSchema):
    name: Field[str]
    power: HeroPowerSchema


@action
async def create_hero(
    payload: HeroInSchema,
    hero_power: HeroPowerSchema = Depends(),
) -> HeroOutSchema:
    return HeroOutSchema(name=payload.name, power=hero_power)


async def main() -> None:
    hero = await create_hero(HeroInSchema(name="Batman"))

    assert_type(hero, HeroOutSchema)
    print("HeroOut:", hero)


if __name__ == "__main__":
    asyncio.run(main())
