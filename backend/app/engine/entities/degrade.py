# Copyright (C) 2026 ArtemNikov
#
"""`Degrade` on the hero: items she carries have a reduced level (SPD `Item.buffedLvl`)."""

import math
from typing import Dict

_degraded_heroes: Dict[str, object] = {}


def reduce_level(level: int) -> int:
    """`Degrade.reduceLevel`: zero or negative levels are unaffected."""
    if level <= 0:
        return level
    return math.floor(math.sqrt(2 * (level - 1)) + 1 + 0.5)


def track(hero) -> None:
    _degraded_heroes[hero.id] = hero


def untrack(hero) -> None:
    _degraded_heroes.pop(hero.id, None)


def degraded_level(item, level: int) -> int:
    """`Item.buffedLvl`: the level of `item` as a hero under Degrade who equips or carries it sees it."""
    for hero in tuple(_degraded_heroes.values()):
        if hero.has_buff("degrade") and any(held is item for held in hero.belongings.all_items()):
            return reduce_level(level)
    return level
