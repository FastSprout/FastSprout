"""Inject HeroPower into a function action that uses typed dataclasses."""

import asyncio
from typing import assert_type

from fastsprout.actions import action
from fastsprout.core import Depends, Field, Schema, typed_dataclass


@typed_dataclass
class HeroIn(Schema):
    name: Field[str]


@typed_dataclass
class HeroPower:
    value: Field[str] = Field(default="Money")


@typed_dataclass
class HeroOut(Schema):
    name: Field[str]
    power: HeroPower


@action
async def create_hero(
    payload: HeroIn,
    hero_power: HeroPower = Depends(),
) -> HeroOut:
    return HeroOut(name=payload.name, power=hero_power)


async def main() -> None:
    hero = await create_hero(HeroIn(name="Batman"))

    assert_type(hero, HeroOut)
    print("HeroOut:", hero)


if __name__ == "__main__":
    asyncio.run(main())
