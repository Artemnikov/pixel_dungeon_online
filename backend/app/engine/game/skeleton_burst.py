# Copyright (C) 2026 ArtemNikov
#
"""Port of the bone explosion in SPD `actors/mobs/Skeleton.die`."""
from __future__ import annotations

from typing import Any, Iterable, List

from app.engine.entities.base import normal_int_range
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.constants import SKELETON_BURST_DAMAGE, SKELETON_BURST_HOLY_ARM_BLOCK, SKELETON_BURST_HOLY_ARM_BLOCK_PALADIN
from app.engine.game.rock_armor import absorb_rock_armor

NEIGHBOURS8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]


def _adjacent_chars(skeleton: Any, floor_mobs: dict, players: Iterable[Any], x: int, y: int) -> List[Any]:
    cells = {(x + dx, y + dy) for dx, dy in NEIGHBOURS8}
    chars = [m for m in (floor_mobs or {}).values()
             if m is not skeleton and m.is_alive and (m.pos.x, m.pos.y) in cells]
    chars += [p for p in (players or ()) if p.is_alive and (p.pos.x, p.pos.y) in cells]
    return chars


def _burst_damage(skeleton: Any, ch: Any) -> int:
    """The damage `ch` takes after the burst's own doubled reductions, before `Char.damage`."""
    from app.engine.systems.combat import _apply_earthroot_armor

    lo, hi = SKELETON_BURST_DAMAGE
    damage = java_round(normal_int_range(lo, hi) * skeleton.asc_mod)
    if ch.has_buff("rock_armor"):
        pre = damage
        damage = absorb_rock_armor(ch, damage)
        damage *= java_round(damage / pre)
    if damage > 0 and ch.has_buff("earthroot_armor"):
        pre = damage
        damage = _apply_earthroot_armor(ch, damage, getattr(ch, "floor_id", 1))
        damage -= pre - damage
    if not ch.has_buff("magic_immune"):
        tracker = ch.get_buff("shield_of_light_tracker")
        if tracker is not None and tracker.source_id == skeleton.id:
            low = 1 + tracker.level
            damage -= normal_int_range(low, 2 * low)
            damage -= normal_int_range(low, 2 * low)
            damage = max(damage, 0)
        if ch.has_buff("holy_ward"):
            from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
            paladin = get_cleric_subclass_strategy(ch).paladin
            damage -= SKELETON_BURST_HOLY_ARM_BLOCK_PALADIN if paladin else SKELETON_BURST_HOLY_ARM_BLOCK
    return max(0, damage - (ch.dr_roll() + ch.dr_roll()))


def bone_explosion(skeleton: Any, floor_mobs: dict, players: Iterable[Any], x: int, y: int) -> None:
    """Every living char next to the dying skeleton takes `NormalIntRange(6, 12)` through the doubled
    DR, then `Char.damage`."""
    for ch in _adjacent_chars(skeleton, floor_mobs, players, x, y):
        ch.take_damage(_burst_damage(skeleton, ch))
