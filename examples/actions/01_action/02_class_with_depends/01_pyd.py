"""Resolve a Pydantic dependency when a class action is called.
HeroPower is supplied by Depends() without becoming part of the HeroIn payload."""

import asyncio
from typing import assert_type

from fastsprout.actions import Action
from fastsprout.core import BaseSchema, Depends, Field


class HeroInSchema(BaseSchema):
    name: Field[str]


class HeroPowerSchema(BaseSchema):
    value: Field[str] = Field(default="Money")


class HeroOutSchema(BaseSchema):
    name: Field[str]
    power: HeroPowerSchema


class CreateHero(Action[HeroInSchema, HeroOutSchema]):
    async def __call__(
        self,
        payload: HeroInSchema,
        hero_power: HeroPowerSchema = Depends(),
    ) -> HeroOutSchema:
        return HeroOutSchema(name=payload.name, power=hero_power)


async def main() -> None:
    hero = await CreateHero()(HeroInSchema(name="Batman"))

    assert_type(hero, HeroOutSchema)
    print("HeroOut:", hero)


if __name__ == "__main__":
    asyncio.run(main())
