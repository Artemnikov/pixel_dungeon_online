# Copyright (C) 2026 ArtemNikov
#
"""Grid, pathing and bookkeeping helpers shared by the Troll Blacksmith
MiningLevel mobs (Crystal Spire/Guardian/Wisp, Gnoll Geomancer/Sapper/Guard)
and the pickaxe/movement code that touches them."""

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
NEIGHBOURS9: Tuple[Cell, ...] = ((0, 0),) + NEIGHBOURS8


def inside_map(floor: FloorState, x: int, y: int) -> bool:
    return 0 < x < floor.width - 1 and 0 < y < floor.height - 1


def in_bounds(floor: FloorState, x: int, y: int) -> bool:
    return 0 <= x < floor.width and 0 <= y < floor.height


def is_solid(floor: FloorState, x: int, y: int) -> bool:
    if not in_bounds(floor, x, y):
        return True
    if floor.flags is None:
        floor.rebuild_flags()
    return bool(floor.flags.solid[y][x])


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
        d = dist[(x, y)]
        for dx, dy in NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in dist or not in_bounds(floor, nx, ny):
                continue
            ok = floor.flags.passable[ny][nx]
            if not ok and flying and floor.flags.avoid[ny][nx]:
                ok = True
            if not ok and allow_crystals and floor.grid[ny][nx] == TileType.MINE_CRYSTAL:
                ok = True
            if ok:
                dist[(nx, ny)] = d + 1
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
            ok = floor.flags.passable[ny][nx]
            if not ok and flying and floor.flags.avoid[ny][nx]:
                ok = True
            if not ok and allow_crystals and floor.grid[ny][nx] == TileType.MINE_CRYSTAL:
                ok = True
            if not ok:
                continue
            visited.add((nx, ny))
            queue.append((nx, ny, first_step if first_step is not None else (dx, dy)))
        if len(visited) > 600:
            break
    return None


def mob_move_times(game) -> Dict[str, float]:
    move_times = getattr(game, "_mob_move_times", None)
    if move_times is None:
        move_times = game._mob_move_times = {}
    return move_times


def wander_goal(game, mob) -> Optional[Cell]:
    return getattr(game, "_mob_wander_targets", {}).get(mob.id)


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
    for p in arena_players(game, floor_id):
        if p.id != exclude_id and p.pos.x == x and p.pos.y == y:
            return True
    for m in floor.mobs.values():
        if m.is_alive and m.id != exclude_id and m.pos.x == x and m.pos.y == y:
            return True
    return False


def find_char_at(game, floor: FloorState, floor_id: int, x: int, y: int):
    for p in arena_players(game, floor_id):
        if p.pos.x == x and p.pos.y == y:
            return p
    for m in floor.mobs.values():
        if m.is_alive and m.pos.x == x and m.pos.y == y:
            return m
    return None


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


def spread_diamond_inside(current: Sequence[Cell], floor: FloorState) -> List[Cell]:
    seen = set(current)
    spread: List[Cell] = []
    for x, y in current:
        for dx, dy in NEIGHBOURS4:
            nx, ny = x + dx, y + dy
            if (nx, ny) in seen or not inside_map(floor, nx, ny):
                continue
            seen.add((nx, ny))
            spread.append((nx, ny))
    return spread


def cell_near_barricade(floor: FloorState, x: int, y: int, include_self: bool = True) -> bool:
    offsets = NEIGHBOURS9 if include_self else NEIGHBOURS8
    for dx, dy in offsets:
        nx, ny = x + dx, y + dy
        if not in_bounds(floor, nx, ny):
            continue
        if floor.grid[ny][nx] == TileType.BARRICADE:
            return True
        if floor.branch_entrance_pos is not None and (nx, ny) == floor.branch_entrance_pos:
            return True
    return False


def sync_partner(mob, floor: FloorState):
    if not mob.partner_id:
        return None
    partner = floor.mobs.get(mob.partner_id)
    if partner is None or not partner.is_alive:
        mob.partner_id = None
        return None
    return partner
