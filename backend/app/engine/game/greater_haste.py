# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/buffs/GreaterHaste.java`: moves cost no time; each move
and each turn uses one of its `left` charges."""

from app.engine.entities.buffs import add_buff, get_buff, remove_buff

GREATER_HASTE_DURATION = 1.0e9  # ends by charges, not by time


def apply_greater_haste(entity, left: int) -> None:
    """`Buff.affect(ch, GreaterHaste.class).set(left)`."""
    add_buff(entity.buffs, "greater_haste", duration=GREATER_HASTE_DURATION, level=int(left))
    buff = get_buff(entity.buffs, "greater_haste")
    if buff is not None:
        buff.level = int(left)


def spend_greater_haste(entity) -> None:
    """`GreaterHaste.spendMove()`."""
    buff = get_buff(getattr(entity, "buffs", None) or [], "greater_haste")
    if buff is None:
        return
    buff.level -= 1
    if buff.level <= 0:
        remove_buff(entity.buffs, "greater_haste")
