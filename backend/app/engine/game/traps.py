# Copyright (C) 2026 ArtemNikov
#
"""MiningLevel trap handlers (levels/traps/GnollRockfallTrap.java)."""

from __future__ import annotations

import random
from collections import deque
from typing import List, Set, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import normal_int_range
from app.engine.entities.blacksmith_quest import GnollGeomancer, GnollGuard
from app.engine.entities.player import Mob as MobEntity

_NEIGHBOURS8 = (
    (-1, -1), (0, -1), (1, -1),
    (-1, 0),           (1, 0),
    (-1, 1),  (0, 1),  (1, 1),
)
_NEIGHBOURS9 = ((0, 0),) + _NEIGHBOURS8

_NON_BOULDER_TILES = frozenset({
    TileType.STAIRS_UP,
    TileType.STAIRS_DOWN,
    TileType.TRAP,
    TileType.SECRET_TRAP,
    TileType.INACTIVE_TRAP,
})


def _trap_gnoll_rockfall(game, floor, player, floor_id: int, is_player: bool, patches: List[dict]):
    cx0, cy0 = player.pos.x, player.pos.y
    if floor.flags is None:
        floor.rebuild_flags()

    # BFS over non-solid cells up to chebyshev distance 2 (5x5 AOE).
    reachable: Set[Tuple[int, int]] = {(cx0, cy0)}
    queue = deque([(cx0, cy0, 0)])
    while queue:
        x, y, d = queue.popleft()
        if d >= 2:
            continue
        for dx, dy in _NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in reachable:
                continue
            if not (0 <= nx < floor.width and 0 <= ny < floor.height):
                continue
            if floor.flags.solid[ny][nx]:
                continue
            reachable.add((nx, ny))
            queue.append((nx, ny, d + 1))

    rock_cells: List[Tuple[int, int]] = []
    for cx, cy in reachable:
        near_barricade = False
        for dx, dy in _NEIGHBOURS9:
            bx, by = cx + dx, cy + dy
            if 0 <= bx < floor.width and 0 <= by < floor.height:
                if floor.grid[by][bx] == TileType.BARRICADE:
                    near_barricade = True
                    break
        if not near_barricade:
            rock_cells.append((cx, cy))

    triggerer_dmg = 0
    triggerer_dealt = 0
    boulder_placed = False

    for cx, cy in rock_cells:
        ch = game._entity_at(floor, floor_id, cx, cy, exclude_id="")
        if ch is not None and ch.is_alive and not isinstance(ch, GnollGeomancer):
            dmg = normal_int_range(6, 12)
            dealt = ch.take_damage(dmg)
            if ch.id == player.id:
                triggerer_dmg = dmg
                triggerer_dealt = dealt
            elif dealt > 0:
                game.add_event("DAMAGE", {"target": ch.id, "amount": dealt}, floor_id=floor_id)
            para_dur = 10.0 if isinstance(ch, GnollGuard) else 3.0
            ch.add_buff("paralysis", duration=para_dur, level=1, stack_mode="extend")
            if not ch.is_alive and isinstance(ch, MobEntity):
                game._finish_kill(None, ch, floor, floor_id)
        elif (
            ch is None
            and (cx, cy) not in floor.traps
            and (cx, cy) not in floor.plants
            and not floor.flags.solid[cy][cx]
            and floor.grid[cy][cx] not in _NON_BOULDER_TILES
            and random.randrange(2) == 0
        ):
            floor.grid[cy][cx] = TileType.MINE_BOULDER
            patches.append({"x": cx, "y": cy, "tile": TileType.MINE_BOULDER})
            boulder_placed = True

    if boulder_placed:
        floor.rebuild_flags()
        game._invalidate_fov_cache()

    game.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": cx0, "y": cy0}, floor_id=floor_id)
    return triggerer_dmg, triggerer_dealt
