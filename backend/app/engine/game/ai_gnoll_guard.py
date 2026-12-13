# Copyright (C) 2026 ArtemNikov
#
"""Gnoll Guard (actors/mobs/GnollGuard.java): spear reach attack at range 2."""

from __future__ import annotations

from app.engine.entities.blacksmith_quest import GnollGuard
from app.engine.game.ai_spd_common import beckon, is_paralysed, mob_attack_cooldown, visible_enemy
from app.engine.game.floor_state import FloorState
from app.engine.game.mining_common import sync_partner
from app.engine.systems.spd_ballistica import PROJECTILE, Ballistica, char_lookup


def _gnoll_guard_can_spear_reach(game, mob: GnollGuard, target, floor: FloorState, floor_id: int) -> bool:
    dist = game._get_distance(mob.pos, target.pos)
    if dist != 2:
        return False
    finder = char_lookup(game, floor, floor_id)
    b1 = Ballistica((mob.pos.x, mob.pos.y), (target.pos.x, target.pos.y), PROJECTILE, floor, finder)
    if b1.collision_pos != (target.pos.x, target.pos.y):
        return False
    b2 = Ballistica((target.pos.x, target.pos.y), (mob.pos.x, mob.pos.y), PROJECTILE, floor, finder)
    return b2.collision_pos == (mob.pos.x, mob.pos.y)


def update_gnoll_guard(game, mob: GnollGuard, floor: FloorState, floor_id: int) -> bool:
    partner = sync_partner(mob, floor)
    if is_paralysed(mob):
        return True

    if mob.ai_state in ("sleeping", "idle"):
        return False

    target = visible_enemy(game, mob, floor, floor_id)
    if target is not None and _gnoll_guard_can_spear_reach(game, mob, target, floor, floor_id):
        cooldown = mob_attack_cooldown(mob)
        if game.attack_ready(mob, cooldown):
            mob._spear_reach_attack = True
            try:
                game.move_entity(mob.id, target.pos.x - mob.pos.x, target.pos.y - mob.pos.y)
            finally:
                mob._spear_reach_attack = False
        return True

    if target is None and mob.ai_state == "wandering" and partner is not None:
        beckon(game, mob, (partner.pos.x, partner.pos.y))

    return False
