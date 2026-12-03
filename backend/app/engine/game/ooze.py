# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/buffs/Ooze.java`.

`set(left)` resets the timer. Each turn: once it has acted, standing in water
(not flying) washes it off before it hurts; otherwise it deals `1 + depth/5`
past depth 5, 1 at depth 5, and a 50% chance of 1 in the sewers. Water also
washes it off right after that turn's damage.
"""

import random

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import is_immune
from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.game.constants import OOZE_DURATION


def apply_ooze(entity, duration: float = OOZE_DURATION) -> None:
    """`Buff.affect(ch, Ooze.class).set(duration)`."""
    if is_immune(entity, "ooze"):
        return
    buff = add_buff(entity.buffs, "ooze", duration=float(duration), level=1, stack_mode="replace")
    if buff is not None:
        buff.state.acted = False


def ooze_damage(depth: int) -> int:
    if depth > 5:
        return 1 + depth // 5
    if depth == 5:
        return 1
    return 1 if random.randint(0, 1) == 0 else 0


def _in_water(entity, floor) -> bool:
    if getattr(entity, "flying", False) or floor is None:
        return False
    x, y = entity.pos.x, entity.pos.y
    return 0 <= y < len(floor.grid) and 0 <= x < len(floor.grid[0]) \
        and floor.grid[y][x] == TileType.FLOOR_WATER


def ooze_turn(entity, floor, depth: int) -> int:
    """One Ooze.act(); returns the damage to deal (the caller applies it)."""
    buff = get_buff(entity.buffs, "ooze")
    if buff is None:
        return 0
    if buff.state.acted and _in_water(entity, floor):
        remove_buff(entity.buffs, "ooze")
        return 0
    buff.state.acted = True
    dmg = ooze_damage(depth)
    if _in_water(entity, floor):
        remove_buff(entity.buffs, "ooze")
    return dmg
