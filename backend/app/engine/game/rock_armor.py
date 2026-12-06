# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `WandOfLivingEarth.RockArmor`: armor capped at twice the
guardian threshold (`8 + 4*wandLevel`); it absorbs half of each hit the hero
takes until used up."""

from contextlib import contextmanager

from app.engine.entities.buffs import add_buff, get_buff, remove_buff

ROCK_ARMOR_DURATION = 1.0e9


_ABSORBED_ALREADY = set()


@contextmanager
def absorbed_already(entity):
    """Damage dealt inside the block was already run through `RockArmor.absorb` by its source."""
    key = id(entity)
    _ABSORBED_ALREADY.add(key)
    try:
        yield
    finally:
        _ABSORBED_ALREADY.discard(key)


def armor_to_guardian(wand_level: int) -> int:
    return 8 + wand_level * 4


def add_rock_armor(entity, wand_level: int, amount: int) -> int:
    """`RockArmor.addArmor(wandLevel, toAdd)`; returns the armor now held."""
    buff = get_buff(entity.buffs, "rock_armor")
    current = buff.level if buff is not None else 0
    level = max(buff.state.wand_level if buff is not None else 0, wand_level)
    total = min(current + max(0, amount), 2 * armor_to_guardian(level))
    buff = add_buff(entity.buffs, "rock_armor", duration=ROCK_ARMOR_DURATION, level=total)
    if buff is not None:
        buff.level = total
        buff.state.wand_level = level
    return total


def absorb_rock_armor(entity, damage: int) -> int:
    """`RockArmor.absorb(damage)`: blocks `damage - damage/2`."""
    buff = get_buff(getattr(entity, "buffs", None) or [], "rock_armor")
    if buff is None or damage <= 0 or id(entity) in _ABSORBED_ALREADY:
        return damage
    block = damage - damage // 2
    if buff.level <= block:
        remaining = damage - buff.level
        remove_buff(entity.buffs, "rock_armor")
        return remaining
    buff.level -= block
    return damage - block
