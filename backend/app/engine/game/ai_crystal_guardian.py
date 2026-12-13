# Copyright (C) 2026 ArtemNikov
#
"""Crystal Guardian (actors/mobs/CrystalGuardian.java): recovery, narrow-passage
slowdown and phasing through crystal toward its target."""

from __future__ import annotations

from typing import Optional

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import chebyshev_distance
from app.engine.entities.blacksmith_quest import CrystalGuardian
from app.engine.game.ai_spd_common import is_paralysed, visible_enemy
from app.engine.game.constants import (
    CRYSTAL_GUARDIAN_NARROW_SPEED,
    CRYSTAL_GUARDIAN_OPEN_SPEED,
    CRYSTAL_GUARDIAN_RECOVER_HEAL,
    GAME_TURN_TICKS,
)
from app.engine.game.floor_state import FloorState
from app.engine.game.mining_common import (
    Cell,
    bfs_distance_map,
    in_bounds,
    throttled_step_toward,
    wander_goal,
)
from app.engine.game.pin_cushion import drop_stuck_items


def shatter_crystal_underfoot(game, mob: CrystalGuardian, floor: FloorState, floor_id: int) -> None:
    if floor.grid[mob.pos.y][mob.pos.x] != TileType.MINE_CRYSTAL:
        return
    floor.grid[mob.pos.y][mob.pos.x] = TileType.FLOOR
    floor.rebuild_flags()
    game._invalidate_fov_cache()
    game.add_event(
        "MAP_PATCH",
        {"tiles": [{"x": mob.pos.x, "y": mob.pos.y, "tile": TileType.FLOOR}]},
        floor_id=floor_id,
    )
    game.add_event(
        "PLAY_SOUND",
        {"sound": "SHATTER", "x": mob.pos.x, "y": mob.pos.y},
        floor_id=floor_id,
    )


def update_crystal_guardian(game, mob: CrystalGuardian, floor: FloorState, floor_id: int) -> bool:
    if mob.recovering:
        if mob.pin_cushion:
            drop_stuck_items(mob, floor)
        mob.recover_ticks += game.sim_ticks
        while mob.recover_ticks >= GAME_TURN_TICKS and mob.recovering:
            mob.recover_ticks -= GAME_TURN_TICKS
            heal = min(CRYSTAL_GUARDIAN_RECOVER_HEAL, mob.max_hp - mob.hp)
            if heal > 0:
                mob.hp += heal
                game.add_event(
                    "HEAL",
                    {"target": mob.id, "amount": heal, "x": mob.pos.x, "y": mob.pos.y},
                    floor_id=floor_id,
                )
            if mob.hp >= mob.max_hp:
                mob.hp = mob.max_hp
                mob.recovering = False
                mob.recover_ticks = 0
        return True

    if floor.flags is None:
        floor.rebuild_flags()
    if in_bounds(floor, mob.pos.x, mob.pos.y) and not floor.flags.open_space[mob.pos.y][mob.pos.x]:
        mob.speed = CRYSTAL_GUARDIAN_NARROW_SPEED
    else:
        mob.speed = CRYSTAL_GUARDIAN_OPEN_SPEED

    if mob.ai_state in ("sleeping", "idle"):
        target = visible_enemy(game, mob, floor, floor_id)
        if target is None:
            return True
        dist_map = bfs_distance_map(floor, (target.pos.x, target.pos.y), allow_crystals=False)
        if (mob.pos.x, mob.pos.y) not in dist_map:
            return True
        mob.ai_state = "hunting"

    if is_paralysed(mob):
        return True

    if mob.ai_state == "hunting":
        target = visible_enemy(game, mob, floor, floor_id)
        goal: Optional[Cell] = None
        if target is not None:
            if game._get_distance(mob.pos, target.pos) <= 1:
                return False
            goal = (target.pos.x, target.pos.y)
        elif mob.last_known_target_pos is not None:
            goal = (mob.last_known_target_pos.x, mob.last_known_target_pos.y)
        else:
            goal = wander_goal(game, mob)

        if goal is not None and goal != (mob.pos.x, mob.pos.y):
            normal_dist = bfs_distance_map(floor, goal, allow_crystals=False).get((mob.pos.x, mob.pos.y))
            direct = chebyshev_distance(mob.pos.x, mob.pos.y, goal[0], goal[1])
            if normal_dist is None or normal_dist > 2 * direct:
                if throttled_step_toward(game, mob, floor, goal, allow_crystals=True):
                    return True

    return False
