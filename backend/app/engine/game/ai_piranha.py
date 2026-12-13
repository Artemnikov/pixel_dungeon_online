# Copyright (C) 2026 ArtemNikov
#
"""Piranha / PhantomPiranha: fish confined to water (SPD `Piranha`, `PhantomPiranha`).

Movement and target gating hook into the generic mob AI through `water_bound`
(see mob_ai_movement.py); this module owns the land check, the death on land and
the Phantom's blinks."""

import random
from collections import deque

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.entities.mobs import PhantomPiranha, Piranha
from app.engine.game.dot_death import finish_dot_kill
from app.engine.game.floor_state import FloorState

_NEIGHBOURS8 = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))


def water_cell_mask(floor: FloorState):
    """`Dungeon.level.water & passable`: the cells a piranha may step on."""
    grid = floor.grid
    return lambda x, y: grid[y][x] == TileType.FLOOR_WATER


def water_connects(floor: FloorState, src: Position, dst: Position, max_dist: int) -> bool:
    """`PathFinder.buildDistanceMap(src, water, max_dist)` reaching `dst`: a swim of at most
    `max_dist` steps joins them (the source cell itself need not be water)."""
    if (src.x, src.y) == (dst.x, dst.y):
        return True
    in_water = water_cell_mask(floor)
    seen = {(src.x, src.y)}
    queue = deque([(src.x, src.y, 0)])
    while queue:
        x, y, dist = queue.popleft()
        if dist >= max_dist:
            continue
        for dx, dy in _NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in seen or not (0 <= nx < floor.width and 0 <= ny < floor.height):
                continue
            if not in_water(nx, ny):
                continue
            if (nx, ny) == (dst.x, dst.y):
                return True
            seen.add((nx, ny))
            queue.append((nx, ny, dist + 1))
    return False


def on_land(mob: Piranha, floor: FloorState) -> bool:
    return floor.grid[mob.pos.y][mob.pos.x] != TileType.FLOOR_WATER


def _update_piranha(game, mob: Piranha, floor: FloorState, floor_id: int) -> bool:
    """`Piranha.act` ahead of the generic AI: resolves a Phantom's pending blink, then a fish out of
    water (or levitating) dies on land. Returns True when the mob needs no further AI this tick."""
    if isinstance(mob, PhantomPiranha) and mob._blink_pending:
        _resolve_blink(game, mob, floor, floor_id)
    if not mob.is_alive:
        return True
    if mob.flying or on_land(mob, floor):
        die_on_land(game, mob, floor, floor_id)
        return True
    return False


def occupy_cell(game, floor: FloorState, floor_id: int, ch) -> None:
    """`Level.occupyCell`'s tail: a piranha displaced onto land dies there."""
    if isinstance(ch, Piranha) and ch.is_alive and on_land(ch, floor):
        die_on_land(game, ch, floor, floor_id)


def die_on_land(game, mob: Piranha, floor: FloorState, floor_id: int) -> None:
    """`Piranha.dieOnLand`: the death of a mob without a killer; a Phantom first tries to blink to water."""
    if isinstance(mob, PhantomPiranha) and teleport_away(game, mob, floor, floor_id):
        return
    finish_dot_kill(game, mob, floor_id)


def _occupied_cells(game, floor: FloorState, floor_id: int, mob) -> set:
    cells = {(m.pos.x, m.pos.y) for m in floor.mobs.values() if m.is_alive and m.id != mob.id}
    cells |= {(p.pos.x, p.pos.y) for p in game._players_on_floor(floor_id) if p.is_alive}
    return cells


def _appear(game, mob: Piranha, x: int, y: int, floor_id: int) -> None:
    """`ScrollOfTeleportation.appear`: relocate with the TELEPORT event clients animate."""
    from_x, from_y = mob.pos.x, mob.pos.y
    mob.pos = Position(x=x, y=y)
    game.add_event("TELEPORT", {
        "player": mob.id, "from_x": from_x, "from_y": from_y, "x": x, "y": y,
    }, floor_id=floor_id)


def teleport_away(game, mob: PhantomPiranha, floor: FloorState, floor_id: int) -> bool:
    """`PhantomPiranha.teleportAway`: a random free water cell, preferring one no hero on the floor can see."""
    if mob.flying:
        return False
    in_water = water_cell_mask(floor)
    occupied = _occupied_cells(game, floor, floor_id, mob)
    candidates = [(x, y) for y in range(floor.height) for x in range(floor.width)
                  if in_water(x, y) and (x, y) not in occupied]
    if not candidates:
        return False
    seen = set()
    for p in game._players_on_floor(floor_id):
        if not p.is_alive:
            continue
        fov = game._fov_from(p.pos, floor, game._view_distance(p), viewer_id=p.id)
        seen.update((x, y) for (x, y) in candidates if fov[y * floor.width + x])
    unseen = [c for c in candidates if c not in seen]
    x, y = random.choice(unseen or candidates)
    _appear(game, mob, x, y, floor_id)
    return True


def _resolve_blink(game, mob: PhantomPiranha, floor: FloorState, floor_id: int) -> None:
    """`PhantomPiranha.damage` aftermath: a fish hurt from afar surfaces beside the attacker and
    turns on it, or teleports away when there is no free water there (or no attacker)."""
    mob._blink_pending = False
    source_id, mob._blink_source_id = mob._blink_source_id, None
    source = None
    if source_id is not None:
        source = game.players.get(source_id) or floor.mobs.get(source_id)
    if source is None:
        teleport_away(game, mob, floor, floor_id)
        return
    in_water = water_cell_mask(floor)
    occupied = _occupied_cells(game, floor, floor_id, mob)
    candidates = [(source.pos.x + dx, source.pos.y + dy) for dx, dy in _NEIGHBOURS8
                  if 0 <= source.pos.x + dx < floor.width and 0 <= source.pos.y + dy < floor.height
                  and in_water(source.pos.x + dx, source.pos.y + dy)
                  and (source.pos.x + dx, source.pos.y + dy) not in occupied]
    if not candidates:
        teleport_away(game, mob, floor, floor_id)
        return
    x, y = random.choice(candidates)
    _appear(game, mob, x, y, floor_id)
    if mob.ai_state != "passive":
        mob.ai_state = "hunting"
    mob.last_known_target_pos = Position(x=source.pos.x, y=source.pos.y)
