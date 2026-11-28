# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `PhysicalEmpower`: `dmgBoost` bonus damage on the next `left`
attacks; `set(dmg, hits)` only replaces a weaker total."""

from app.engine.entities.buffs import add_buff, get_buff, remove_buff

PHYSICAL_EMPOWER_DURATION = 1.0e9


def set_physical_empower(entity, dmg: int, hits: int) -> None:
    buff = get_buff(entity.buffs, "physical_empower")
    current = (buff.level * buff.state.dmg) if buff is not None else 0
    if dmg * hits > current:
        buff = add_buff(entity.buffs, "physical_empower", duration=PHYSICAL_EMPOWER_DURATION, level=hits)
        if buff is not None:
            buff.state.dmg = dmg


def use_physical_empower(entity) -> int:
    buff = get_buff(entity.buffs, "physical_empower")
    if buff is None:
        return 0
    bonus = buff.state.dmg
    buff.level -= 1
    if buff.level <= 0:
        remove_buff(entity.buffs, "physical_empower")
    return bonus
