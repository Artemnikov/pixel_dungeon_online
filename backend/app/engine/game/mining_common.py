# Copyright (C) 2026 ArtemNikov
#
"""Grid, pathing and bookkeeping helpers shared by the Troll Blacksmith
MiningLevel mobs and the pickaxe/movement code that touches them."""

from __future__ import annotations

import time
from collections import deque
from typing import Dict, List, Optional, Sequence, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.char_speed import time_scale
from app.engine.game.ai_spd_common import interrupt_players_near, mob_speed
from app.engine.game.boss_targets import arena_players
from app.engine.game.constants import (
    AUTO_MOVE_INTERVAL,
    GAME_LOOP_HZ,
    GAME_TURN_TICKS,
    MINING_MOB_STEP_INTERVAL_MULT,
    TARGETED_CELLS_COLOR_RED,
)
from app.engine.game.floor_state import FloorState

Cell = Tuple[int, int]

NEIGHBOURS4: Tuple[Cell, ...] = ((0, -1), (1, 0), (0, 1), (-1, 0))
NEIGHBOURS8: Tuple[Cell, ...] = (
    (-1, -1), (0, -1), (1, -1),
    (-1, 0),           (1, 0),
    (-1, 1),  (0, 1),  (1, 1),
)
BFS_VISIT_LIMIT = 600


def in_bounds(floor: FloorState, x: int, y: int) -> bool:
    return 0 <= x < floor.width and 0 <= y < floor.height


def is_solid(floor: FloorState, x: int, y: int) -> bool:
    if not in_bounds(floor, x, y):
        return True
    if floor.flags is None:
        floor.rebuild_flags()
    return bool(floor.flags.solid[y][x])


def _enterable(floor: FloorState, x: int, y: int, allow_crystals: bool, flying: bool) -> bool:
    return bool(
        floor.flags.passable[y][x]
        or (flying and floor.flags.avoid[y][x])
        or (allow_crystals and floor.grid[y][x] == TileType.MINE_CRYSTAL)
    )


def bfs_distance_map(
    floor: FloorState,
    origin: Cell,
    *,
    allow_crystals: bool = False,
    flying: bool = False,
) -> Dict[Cell, int]:
    if floor.flags is None:
        floor.rebuild_flags()
    dist: Dict[Cell, int] = {origin: 0}
    queue = deque([origin])
    while queue:
        x, y = queue.popleft()
        for dx, dy in NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in dist or not in_bounds(floor, nx, ny):
                continue
            if _enterable(floor, nx, ny, allow_crystals, flying):
                dist[(nx, ny)] = dist[(x, y)] + 1
                queue.append((nx, ny))
    return dist


def bfs_next_step(
    floor: FloorState,
    start: Cell,
    goal: Cell,
    *,
    allow_crystals: bool = False,
    flying: bool = False,
    exclude_mob_id: Optional[str] = None,
) -> Optional[Cell]:
    if start == goal:
        return None
    if floor.flags is None:
        floor.rebuild_flags()
    occupied = {
        (m.pos.x, m.pos.y)
        for m in floor.mobs.values()
        if m.is_alive and m.id != exclude_mob_id
    }
    queue = deque([(start[0], start[1], None)])
    visited = {start}
    while queue:
        x, y, first_step = queue.popleft()
        if (x, y) == goal:
            return first_step
        for dx, dy in NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in visited or not in_bounds(floor, nx, ny):
                continue
            if (nx, ny) != goal and (nx, ny) in occupied:
                continue
            if not _enterable(floor, nx, ny, allow_crystals, flying):
                continue
            visited.add((nx, ny))
            queue.append((nx, ny, first_step or (dx, dy)))
        if len(visited) > BFS_VISIT_LIMIT:
            break
    return None


def mob_move_times(game) -> Dict[str, float]:
    move_times = getattr(game, "_mob_move_times", None)
    if move_times is None:
        move_times = game._mob_move_times = {}
    return move_times


def wander_goal(game, mob) -> Optional[Cell]:
    return getattr(game, "_mob_wander_targets", {}).get(mob.id)


def chase_goal(game, mob, target) -> Optional[Cell]:
    if target is not None:
        return (target.pos.x, target.pos.y)
    if mob.ai_state == "hunting" and mob.last_known_target_pos is not None:
        return (mob.last_known_target_pos.x, mob.last_known_target_pos.y)
    return wander_goal(game, mob)


def throttled_step_toward(
    game,
    mob,
    floor: FloorState,
    goal: Cell,
    *,
    allow_crystals: bool = False,
    flying: bool = False,
) -> bool:
    """Step one BFS cell toward `goal` at most once per throttle interval.
    True when the mob stepped or must wait for the interval, False when no
    path exists."""
    move_times = mob_move_times(game)
    now = time.time()
    move_interval = (
        MINING_MOB_STEP_INTERVAL_MULT * AUTO_MOVE_INTERVAL / max(0.1, mob_speed(mob)) / time_scale(mob)
    )
    if now - move_times.get(mob.id, 0.0) < move_interval:
        return True
    step = bfs_next_step(
        floor,
        (mob.pos.x, mob.pos.y),
        goal,
        allow_crystals=allow_crystals,
        flying=flying,
        exclude_mob_id=mob.id,
    )
    if step is None:
        return False
    move_times[mob.id] = now
    game.move_entity(mob.id, step[0], step[1])
    return True


def telegraph_ticks(game, secs: float) -> int:
    if getattr(game, "game_mode", None) == "turnbased":
        return GAME_TURN_TICKS
    return max(1, int(round(secs * GAME_LOOP_HZ)))


def announce_targeted_cells(game, mob, cells: Sequence[Cell], floor_id: int, secs: float) -> None:
    game.add_event(
        "TARGETED_CELLS",
        {
            "mob": mob.id,
            "cells": [[x, y] for x, y in cells],
            "color": TARGETED_CELLS_COLOR_RED,
            "duration": secs,
        },
        floor_id=floor_id,
    )
    interrupt_players_near(game, floor_id, cells)


def is_cell_occupied(game, floor: FloorState, floor_id: int, x: int, y: int, exclude_id: Optional[str] = None) -> bool:
    return any(
        ch.id != exclude_id and ch.pos.x == x and ch.pos.y == y
        for ch in _characters(game, floor, floor_id)
    )


def find_char_at(game, floor: FloorState, floor_id: int, x: int, y: int):
    return next((ch for ch in _characters(game, floor, floor_id) if ch.pos.x == x and ch.pos.y == y), None)


def _characters(game, floor: FloorState, floor_id: int) -> List:
    return arena_players(game, floor_id) + [m for m in floor.mobs.values() if m.is_alive]


def spread_diamond_crystal(current: Sequence[Cell], floor: FloorState) -> List[Cell]:
    seen = set(current)
    spread: List[Cell] = []
    for x, y in current:
        for dx, dy in NEIGHBOURS4:
            nx, ny = x + dx, y + dy
            if (nx, ny) in seen or not in_bounds(floor, nx, ny):
                continue
            if not is_solid(floor, nx, ny) or floor.grid[ny][nx] == TileType.MINE_CRYSTAL:
                seen.add((nx, ny))
                spread.append((nx, ny))
    return spread
