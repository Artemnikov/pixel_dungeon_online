# Copyright (C) 2026 ArtemNikov
#
"""Crystal Wisp (actors/mobs/CrystalWisp.java): ranged zap and phasing through
crystal while chasing."""

from __future__ import annotations

import time
from typing import Optional

from app.engine.entities.base import Position, normal_int_range
from app.engine.entities.blacksmith_quest import CrystalWisp
from app.engine.game.ai_ranged_common import ranged_accuracy_roll, ranged_death_check
from app.engine.game.ai_spd_common import is_paralysed, mob_attack_cooldown, visible_enemy
from app.engine.game.constants import CRYSTAL_WISP_DAMAGE_MAX, CRYSTAL_WISP_DAMAGE_MIN
from app.engine.game.floor_state import FloorState
from app.engine.game.mining_common import Cell, throttled_step_toward, wander_goal
from app.engine.systems.spd_ballistica import MAGIC_BOLT, Ballistica, char_lookup


def _crystal_wisp_zap(game, mob: CrystalWisp, target, floor_id: int) -> None:
    if getattr(mob, "invisible", 0) > 0:
        mob.invisible = 0
    mob.last_attack_time = time.time()

    game.add_event(
        "RANGED_ATTACK",
        {
            "source": mob.id,
            "x": mob.pos.x,
            "y": mob.pos.y,
            "target_x": target.pos.x,
            "target_y": target.pos.y,
            "projectile": "light_missile",
            "beam_type": "light_beam",
            "crit": False,
            "grim_proc": False,
            "sound": "ZAP",
        },
        floor_id=floor_id,
    )
    game.add_event("PLAY_SOUND", {"sound": "ZAP", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)

    if not ranged_accuracy_roll(game, mob, target, floor_id):
        return

    dmg = round(normal_int_range(CRYSTAL_WISP_DAMAGE_MIN, CRYSTAL_WISP_DAMAGE_MAX) * getattr(mob, "asc_mod", 1.0))
    dealt = target.take_magic_damage(dmg)
    game.add_event(
        "ATTACK",
        {
            "source": mob.id,
            "target": target.id,
            "damage": dealt,
            "surprise": False,
            "crit": False,
            "grim_proc": False,
        },
        floor_id=floor_id,
    )
    game.add_event("DAMAGE", {"target": target.id, "amount": dealt}, floor_id=floor_id)
    ranged_death_check(game, target, floor_id)


def update_crystal_wisp(game, mob: CrystalWisp, floor: FloorState, floor_id: int) -> bool:
    if is_paralysed(mob):
        return True

    target = visible_enemy(game, mob, floor, floor_id)
    if target is not None and mob.ai_state in ("sleeping", "idle", "wandering"):
        mob.ai_state = "hunting"

    if target is not None:
        dist = game._get_distance(mob.pos, target.pos)
        if dist <= 1:
            return False
        finder = char_lookup(game, floor, floor_id)
        aim = Ballistica((mob.pos.x, mob.pos.y), (target.pos.x, target.pos.y), MAGIC_BOLT, floor, finder)
        if aim.collision_pos == (target.pos.x, target.pos.y):
            cooldown = mob_attack_cooldown(mob)
            if game.attack_ready(mob, cooldown):
                _crystal_wisp_zap(game, mob, target, floor_id)
            return True

    # Phase through MINE_CRYSTAL when chasing or moving toward beckon/last-seen goal.
    goal: Optional[Cell] = None
    if target is not None:
        goal = (target.pos.x, target.pos.y)
    elif mob.ai_state == "hunting" and mob.last_known_target_pos is not None:
        goal = (mob.last_known_target_pos.x, mob.last_known_target_pos.y)
    else:
        goal = wander_goal(game, mob)

    if goal is not None and goal != (mob.pos.x, mob.pos.y):
        normal_step = game._get_next_step_to(mob.pos, Position(x=goal[0], y=goal[1]), floor_id=floor_id, flying=True)
        if normal_step is None:
            if throttled_step_toward(game, mob, floor, goal, allow_crystals=True, flying=True):
                return True

    return False
