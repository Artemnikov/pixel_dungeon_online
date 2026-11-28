# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/buffs/Barkskin.java`.

Barkskin of `level` decays by 1 every `interval` turns, so it lasts
`level * interval` turns. SPD keeps one instance per interval and applies the
strongest; the port keeps one buff and `conditionallyAppend` replaces it when
the new level is at least the current one.
"""

import math

from app.engine.entities.buffs import add_buff, get_buff


def decaying_level(entity, buff_type: str) -> int:
    """Level of a buff that loses 1 level every `interval` turns (Barkskin,
    ArcaneArmor): the level left after the whole intervals that passed."""
    buff = get_buff(getattr(entity, "buffs", None) or [], buff_type)
    if buff is None or buff.remaining <= 0:
        return 0
    interval = max(1.0, float(buff.interval or 1.0))
    return int(math.ceil(buff.remaining / interval - 1e-9))


def barkskin_level(entity) -> int:
    """`Barkskin.currentLevel`."""
    return decaying_level(entity, "barkskin")


def arcane_armor_level(entity) -> int:
    return decaying_level(entity, "arcane_armor")


def apply_arcane_armor(entity, value: int, interval: int) -> None:
    """`ArcaneArmor.set(value, time)`: overrides when
    `sqrt(interval) * level < sqrt(time) * value`."""
    buff = get_buff(entity.buffs, "arcane_armor")
    if buff is not None:
        current = arcane_armor_level(entity)
        if math.sqrt(max(1.0, buff.interval)) * current >= math.sqrt(interval) * value:
            return
    buff = add_buff(entity.buffs, "arcane_armor", duration=float(value * interval), level=value)
    if buff is not None:
        buff.interval = float(interval)


def apply_barkskin(entity, level: int, interval: int) -> None:
    """`Barkskin.conditionallyAppend(ch, level, interval)`."""
    if level <= 0:
        return
    if barkskin_level(entity) > level:
        return
    buff = add_buff(entity.buffs, "barkskin", duration=float(level * interval), level=level)
    if buff is not None:
        buff.interval = float(interval)


def sync_barkskin(entity) -> None:
    buff = get_buff(getattr(entity, "buffs", None) or [], "barkskin")
    if buff is not None:
        buff.level = barkskin_level(entity)


def apply_adrenaline_surge(entity, boost: int, interval: float) -> None:
    """`AdrenalineSurge.reset(boost, interval)`: +boost STR, losing 1 every
    `interval` turns."""
    buff = add_buff(entity.buffs, "adrenaline_surge", duration=float(boost * interval), level=boost)
    if buff is not None:
        buff.interval = float(interval)
