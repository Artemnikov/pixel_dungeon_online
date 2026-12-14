# Copyright (C) 2026 ArtemNikov
#
"""Crystal Guardian (actors/mobs/CrystalGuardian.java): recovery, narrow-passage
slowdown and phasing through crystal toward its target."""

from __future__ import annotations

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import chebyshev_distance
from app.engine.game.ai_spd_common import is_paralysed, visible_enemy
from app.engine.game.constants import (
    CRYSTAL_GUARDIAN_NARROW_SPEED,
    CRYSTAL_GUARDIAN_OPEN_SPEED,
    CRYSTAL_GUARDIAN_RECOVER_HEAL,
    GAME_TURN_TICKS,
)
from app.engine.game.floor_state import FloorState
from app.engine.game.mining_common import (
    bfs_distance_map,
    chase_goal,
    in_bounds,
    throttled_step_toward,
)
from app.engine.game.pin_cushion import drop_stuck_items


def shatter_crystal_underfoot(game, mob, floor: FloorState, floor_id: int) -> None:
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


def kill_guardian_from_spire(game, guardian, floor: FloorState, floor_id: int) -> None:
    if not guardian.is_alive:
        return
    guardian.kill_from_spire()
    guardian.die(
        floor_mobs=floor.mobs,
        tile_x=guardian.pos.x,
        tile_y=guardian.pos.y,
        players=list(game._players_on_floor(floor_id)),
    )
    game.add_event("DEATH", {"target": guardian.id}, floor_id=floor_id)
    game.handle_mob_death(guardian, floor, floor_id)


def _recover(game, mob, floor: FloorState, floor_id: int) -> None:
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


def update_crystal_guardian(game, mob, floor: FloorState, floor_id: int) -> None:
    if mob.recovering:
        _recover(game, mob, floor, floor_id)
        return

    if floor.flags is None:
        floor.rebuild_flags()
    mob.speed = CRYSTAL_GUARDIAN_OPEN_SPEED
    if in_bounds(floor, mob.pos.x, mob.pos.y) and not floor.flags.open_space[mob.pos.y][mob.pos.x]:
        mob.speed = CRYSTAL_GUARDIAN_NARROW_SPEED

    if mob.ai_state in ("sleeping", "idle"):
        target = visible_enemy(game, mob, floor, floor_id)
        if target is None:
            return
        dist_map = bfs_distance_map(floor, (target.pos.x, target.pos.y), allow_crystals=False)
        if (mob.pos.x, mob.pos.y) not in dist_map:
            return
        mob.ai_state = "hunting"

    if is_paralysed(mob):
        return

    if mob.ai_state != "hunting":
        return game._tick_generic_mob_ai(mob, floor, floor_id)

    target = visible_enemy(game, mob, floor, floor_id)
    if target is not None and game._get_distance(mob.pos, target.pos) <= 1:
        return game._tick_generic_mob_ai(mob, floor, floor_id)

    goal = chase_goal(game, mob, target)
    if goal is None or goal == (mob.pos.x, mob.pos.y):
        return game._tick_generic_mob_ai(mob, floor, floor_id)
    normal_dist = bfs_distance_map(floor, goal, allow_crystals=False).get((mob.pos.x, mob.pos.y))
    direct = chebyshev_distance(mob.pos.x, mob.pos.y, goal[0], goal[1])
    reachable_directly = normal_dist is not None and normal_dist <= 2 * direct
    if reachable_directly or not throttled_step_toward(game, mob, floor, goal, allow_crystals=True):
        game._tick_generic_mob_ai(mob, floor, floor_id)
