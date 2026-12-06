"""Scroll of Metamorphosis talent rules (`ScrollOfMetamorphosis.java`,
`TalentsPane`, `TalentButton` METAMORPH_REPLACE).

Only class talents can be metamorphosed (never subclass or armor ability
talents). A replacement is one random talent per other hero class, drawn from
that class's talents of the same tier.
"""

from __future__ import annotations

from typing import Any, MutableMapping, Sequence, Tuple

from app.engine.entities.talent_data.tree import (
    CLASS_TALENTS,
    MAX_TALENT_TIERS,
    TIER_THRESHOLDS,
    base_class,
)

# SPD `HeroClass.values()`.
HERO_CLASSES: Tuple[str, ...] = ("warrior", "mage", "rogue", "huntress", "duelist", "cleric")
METAMORPH_TIERS = 3


def tiers_available(level: int, has_subclass: bool, has_armor_ability: bool) -> int:
    """`TalentsPane` outside INFO mode: the tiers the hero has unlocked."""
    available = 1
    while available < MAX_TALENT_TIERS and level + 1 >= TIER_THRESHOLDS[available + 1]:
        available += 1
    if available > 2 and not has_subclass:
        return 2
    if available > 3 and not has_armor_ability:
        return 3
    return available


def choosable_talents(class_type: str, replacements: MutableMapping[str, str], level: int,
                      has_subclass: bool, has_armor_ability: bool) -> Tuple[Tuple[str, ...], ...]:
    """`WndMetamorphChoose`: the hero's class talents per unlocked tier (tiers 1-3)."""
    shown = min(tiers_available(level, has_subclass, has_armor_ability), METAMORPH_TIERS)
    tiers = CLASS_TALENTS[base_class(class_type)]
    return tuple(tuple(replacements.get(tid, tid) for tid in tiers[i]) for i in range(shown))


def replacement_options(current_tier: Sequence[str], tier: int, replacing: str, rng: Any) -> list:
    """`WndMetamorphReplace`: for each hero class that does not hold `replacing`
    in this tier, a random talent of that class's tier the hero does not have."""
    options: list = []
    for cls in HERO_CLASSES:
        pool = list(CLASS_TALENTS[cls][tier - 1])
        replacing_in_set = False
        for tid in tuple(pool):
            if tid == replacing:
                replacing_in_set = True
                break
            if tid in current_tier:
                pool.remove(tid)
        if not replacing_in_set and pool:
            pick = rng.choice(pool)
            if pick not in options:
                options.append(pick)
    return options


def record_replacement(replacements: MutableMapping[str, str], replacing: str, talent: str) -> None:
    """`TalentButton` METAMORPH_REPLACE: record `replacing -> talent`, folding chains
    (a->b->a clears the entry, a->b->c becomes a->c)."""
    if replacing not in replacements.values():
        replacements[replacing] = talent
    elif replacements.get(talent) == replacing:
        del replacements[talent]
    else:
        for original in list(replacements):
            if replacements[original] == replacing:
                replacements[original] = talent

