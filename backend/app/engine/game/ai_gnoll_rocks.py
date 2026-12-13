# Copyright (C) 2026 ArtemNikov
#
"""Rock throw and rockfall abilities shared by the Gnoll Geomancer and Gnoll
Sapper (actors/mobs/GnollGeomancer.java, GnollSapper.java)."""

from __future__ import annotations

import math
import random
from typing import List, Optional, Set

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import chebyshev_distance
from app.engine.entities.blacksmith_quest import (
    GnollGeomancer,
    GnollRockCaster,
    GnollSapper,
    PendingRockfall,
)
from app.engine.entities.player import Mob as MobEntity
from app.engine.game.boss_targets import mob_fov
from app.engine.game.constants import GNOLL_ABILITY_TELEGRAPH_SECS
from app.engine.game.floor_state import FloorState
from app.engine.game.mining_common import (
    NEIGHBOURS8,
    Cell,
    announce_targeted_cells,
    cell_near_barricade,
    find_char_at,
    in_bounds,
    inside_map,
    is_solid,
    telegraph_ticks,
)
from app.engine.game.mining_rockfall import apply_rockfall_hit
from app.engine.game.throw_char import throw_along
from app.engine.systems.spd_ballistica import (
    MAGIC_BOLT,
    PROJECTILE,
    Ballistica,
    char_lookup,
)


def prep_rock_throw_attack(
    game,
    target,
    source: MobEntity,
    floor: FloorState,
    floor_id: int,
    exclude_cells: Optional[Set[Cell]] = None,
) -> Optional[Ballistica]:
    fov = mob_fov(game, source, floor_id)
    excluded: Set[Cell] = set(exclude_cells or ())
    for m in floor.mobs.values():
        if not m.is_alive or not isinstance(m, GnollRockCaster):
            continue
        if m.pending_boulders:
            for c in m.pending_boulders.sources:
                excluded.add((c[0], c[1]))

    finder = char_lookup(game, floor, floor_id)
    candidates: List[Cell] = []
    for cx, cy in fov:
        if (cx, cy) in excluded:
            continue
        if not in_bounds(floor, cx, cy) or floor.grid[cy][cx] != TileType.MINE_BOULDER:
            continue
        aim = Ballistica((cx, cy), (target.pos.x, target.pos.y), PROJECTILE, floor, finder)
        if aim.collision_pos == (target.pos.x, target.pos.y):
            candidates.append((cx, cy))

    if not candidates:
        return None

    best = min(candidates, key=lambda c: math.hypot(c[0] - target.pos.x, c[1] - target.pos.y))
    return Ballistica(best, (target.pos.x, target.pos.y), PROJECTILE, floor, finder)


def do_rock_throw_attack(
    game,
    source: MobEntity,
    sources: List[Cell],
    target_pos: Cell,
    floor: FloorState,
    floor_id: int,
) -> None:
    knocked: Set[str] = set()
    patches = []

    for sx, sy in sources:
        if not in_bounds(floor, sx, sy) or floor.grid[sy][sx] != TileType.MINE_BOULDER:
            continue
        floor.grid[sy][sx] = TileType.FLOOR
        patches.append({"x": sx, "y": sy, "tile": TileType.FLOOR})
        floor.rebuild_flags()
        game._invalidate_fov_cache()

        finder = char_lookup(game, floor, floor_id)
        rock_path = Ballistica((sx, sy), target_pos, MAGIC_BOLT, floor, finder)
        ix, iy = rock_path.collision_pos

        game.add_event(
            "RANGED_ATTACK",
            {
                "source": source.id,
                "x": sx,
                "y": sy,
                "target_x": ix,
                "target_y": iy,
                "projectile": "boulder",
                "crit": False,
                "grim_proc": False,
                "sound": "ROCKS",
            },
            floor_id=floor_id,
        )
        game.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": ix, "y": iy}, floor_id=floor_id)

        ch = find_char_at(game, floor, floor_id, ix, iy)
        if ch is not None and not isinstance(ch, GnollGeomancer):
            apply_rockfall_hit(game, ch, floor, floor_id, source, shake_on_hit=True)
            if ch.is_alive and ch.id not in knocked and len(rock_path.path) > rock_path.dist + 1:
                next_cell = rock_path.path[rock_path.dist + 1]
                throw_along(
                    game, floor, floor_id, ch, next_cell, 1,
                    False, False, game.add_event,
                )
                knocked.add(ch.id)
        elif ch is None:
            game.trigger_trap_at(floor, ix, iy, floor_id)

    if patches:
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)


def prep_rockfall_attack(
    game,
    target,
    source: MobEntity,
    floor: FloorState,
    floor_id: int,
    radius: int,
    avoid_barricades: bool = True,
) -> bool:
    rcx, rcy = target.pos.x, target.pos.y

    safe_cell: Optional[Cell] = None
    for _ in range(40):
        ox, oy = random.choice(NEIGHBOURS8)
        cand = (rcx + ox, rcy + oy)
        if not in_bounds(floor, cand[0], cand[1]) or cand == (source.pos.x, source.pos.y):
            continue
        if is_solid(floor, cand[0], cand[1]) and random.randrange(5) != 0:
            continue
        if cand in floor.traps and random.randrange(5) != 0:
            continue
        safe_cell = cand
        break

    if safe_cell is None:
        fallback = [
            (rcx + ox, rcy + oy)
            for ox, oy in NEIGHBOURS8
            if in_bounds(floor, rcx + ox, rcy + oy) and (rcx + ox, rcy + oy) != (source.pos.x, source.pos.y)
        ]
        safe_cell = random.choice(fallback) if fallback else (rcx, rcy)

    rock_cells: List[Cell] = []
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            cx, cy = rcx + dx, rcy + dy
            if not inside_map(floor, cx, cy):
                continue
            if avoid_barricades and cell_near_barricade(floor, cx, cy, include_self=True):
                continue
            if is_solid(floor, cx, cy) or (cx, cy) == safe_cell:
                continue
            ch = find_char_at(game, floor, floor_id, cx, cy)
            if isinstance(ch, GnollGeomancer):
                continue
            if isinstance(source, GnollGeomancer) and isinstance(ch, GnollSapper):
                continue
            d = max(abs(dx), abs(dy))
            if random.randrange(1 + d // 2) == 0:
                rock_cells.append((cx, cy))

    if rock_cells:
        announce_targeted_cells(game, source, rock_cells, floor_id, GNOLL_ABILITY_TELEGRAPH_SECS)

    source.pending_rockfall = PendingRockfall(
        cells=rock_cells,
        ticks_left=telegraph_ticks(game, GNOLL_ABILITY_TELEGRAPH_SECS),
    )
    return True


def resolve_rockfall(game, source: MobEntity, cells: List[Cell], floor: FloorState, floor_id: int) -> None:
    patches = []
    for cx, cy in cells:
        if not in_bounds(floor, cx, cy):
            continue
        ch = find_char_at(game, floor, floor_id, cx, cy)
        if ch is not None and not isinstance(ch, GnollGeomancer):
            apply_rockfall_hit(game, ch, floor, floor_id, source)
        elif ch is None:
            near_entrance = (
                floor.branch_entrance_pos is not None
                and chebyshev_distance(cx, cy, floor.branch_entrance_pos[0], floor.branch_entrance_pos[1]) <= 1
            )
            if (
                not is_solid(floor, cx, cy)
                and floor.grid[cy][cx] != TileType.FLOOR_WOOD
                and not near_entrance
                and (cx, cy) not in floor.traps
                and (cx, cy) not in floor.plants
                and random.randrange(3) == 0
            ):
                floor.grid[cy][cx] = TileType.MINE_BOULDER
                patches.append({"x": cx, "y": cy, "tile": TileType.MINE_BOULDER})

    if patches:
        floor.rebuild_flags()
        game._invalidate_fov_cache()
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)

    game.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": source.pos.x, "y": source.pos.y}, floor_id=floor_id)


def tick_gnoll_pending_abilities(game, mob: GnollRockCaster, floor: FloorState, floor_id: int) -> None:
    pb = mob.pending_boulders
    if pb:
        pb.ticks_left -= game.sim_ticks
        if pb.ticks_left <= 0:
            mob.pending_boulders = None
            do_rock_throw_attack(game, mob, [tuple(c) for c in pb.sources], tuple(pb.target), floor, floor_id)

    pr = mob.pending_rockfall
    if pr:
        pr.ticks_left -= game.sim_ticks
        if pr.ticks_left <= 0:
            mob.pending_rockfall = None
            resolve_rockfall(game, mob, [tuple(c) for c in pr.cells], floor, floor_id)
