# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `GeyserTrap.activate` (also run by the Aqua Brew's `shatter`) and `Level.setCellToWater`."""

import random
from typing import Optional, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.spd_levelgen.geom import build_distance_map_limited
from app.engine.entities.base import normal_int_range
from app.engine.entities.buffs import remove_buff
from app.engine.entities.player import Player
from app.engine.game.constants import GEYSER_FIERY_DAMAGE_FACTOR, GEYSER_KNOCKBACK_POWER, GEYSER_WATER_RADIUS
from app.engine.game.dot_death import finish_dot_kill
from app.engine.game.elemental_blast import _clear_fire
from app.engine.game.throw_char import throw_along, throw_past
from app.engine.systems.spd_ballistica import STOP_TARGET, Ballistica

_NEIGHBOURS8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]

_WATERABLE = frozenset({
    TileType.FLOOR, TileType.FLOOR_GRASS, TileType.EMBERS, TileType.FLOOR_WOOD,
    TileType.HIGH_GRASS, TileType.FURROWED_GRASS, TileType.EMPTY_DECO,
})
_TRAP_TILES = frozenset({TileType.SECRET_TRAP, TileType.TRAP, TileType.INACTIVE_TRAP})


def _under_custom_tile(floor, x: int, y: int) -> bool:
    for layer in floor.custom_tiles:
        col, row = x - layer["x"], y - layer["y"]
        if 0 <= col < layer["w"] and 0 <= row < layer["h"] and layer["tiles"][row][col] not in (None, -1):
            return True
    return False


def set_cell_to_water(floor, x: int, y: int, include_traps: bool) -> bool:
    """`Level.setCellToWater`: plain floor, grass, embers and (with `include_traps`) traps turn to water."""
    if _under_custom_tile(floor, x, y):
        return False
    tile = floor.grid[y][x]
    if tile in _WATERABLE:
        floor.grid[y][x] = TileType.FLOOR_WATER
        return True
    if include_traps and tile in _TRAP_TILES:
        floor.grid[y][x] = TileType.FLOOR_WATER
        floor.traps.pop((x, y), None)
        return True
    return False


def _flood(game, floor, floor_id: int, x: int, y: int, patches: Optional[list]) -> None:
    """The cells within 2 steps of the trap (the outer ring two in three) turn to water and lose their fire."""
    w, h = floor.width, floor.height
    solid = floor.flags.solid
    distance = build_distance_map_limited(y * w + x, [not solid[i // w][i % w] for i in range(w * h)], w, h,
                                          GEYSER_WATER_RADIUS)
    flooded = []
    for i, d in enumerate(distance):
        if d is None:
            continue
        cx, cy = i % w, i // w
        if d == GEYSER_WATER_RADIUS and random.randrange(3) == 0:
            continue
        if set_cell_to_water(floor, cx, cy, True):
            flooded.append({"x": cx, "y": cy, "tile": TileType.FLOOR_WATER})
        _clear_fire(floor, (cx, cy))
    if not flooded:
        return
    floor.rebuild_flags()
    if patches is None:
        game.add_event("MAP_PATCH", {"tiles": flooded}, floor_id=floor_id)
        return
    wet = {(p["x"], p["y"]) for p in flooded}
    patches[:] = [p for p in patches if (p["x"], p["y"]) not in wet] + flooded


def _scalds(game, floor_id: int, ch, factor: float) -> None:
    """A fiery character takes the damage of a bomb, scaled by `factor`."""
    depth = game.scaling_depth(floor_id)
    damage = int(normal_int_range(5 + depth, 10 + depth * 2) * factor)
    ch.take_damage(damage)
    game.add_event("DAMAGE", {"target": ch.id, "amount": damage, "water": True}, floor_id=floor_id)


def _settle(game, floor, floor_id: int, ch, source_id: Optional[str]) -> None:
    if not ch.is_alive and not isinstance(ch, Player) and ch.id in floor.mobs:
        finish_dot_kill(game, ch, floor_id, source_id, award_exp=True)


def _knock_center(game, floor, floor_id: int, x: int, y: int, ch, knock_to: Optional[Tuple[int, int]],
                  source_id: Optional[str]) -> None:
    target = knock_to
    if target is None:
        if isinstance(ch, Player):
            avoid, w, h = floor.flags.avoid, floor.width, floor.height
            candidates = [(x + dx, y + dy) for dx, dy in _NEIGHBOURS8
                          if 0 <= x + 2 * dx < w and 0 <= y + 2 * dy < h
                          and not avoid[y + dy][x + dx] and not avoid[y + 2 * dy][x + 2 * dx]]
            target = random.choice(candidates) if candidates else None
        else:
            dx, dy = random.choice(_NEIGHBOURS8)
            target = (x + dx, y + dy)
    if "FIERY" in (getattr(ch, "properties", None) or ()):
        _scalds(game, floor_id, ch, 1.0)
    if ch.is_alive and target is not None:
        remove_buff(ch.buffs, "burning")
        throw_along(game, floor, floor_id, ch, target, GEYSER_KNOCKBACK_POWER, True, True, game.add_event)
    _settle(game, floor, floor_id, ch, source_id)


def activate_geyser(game, floor, floor_id: int, x: int, y: int, source_id: Optional[str] = None,
                    center_knock: Optional[Tuple[int, int]] = None, patches: Optional[list] = None) -> None:
    """`GeyserTrap.activate()`: water floods the surroundings, fire is put out, and every adjacent character is
    thrown away from the trap (the one on it in `center_knock`'s direction, or a random one). `source_id` is the
    hero whose brew it is. The flooded
    tiles join `patches` (a trap's pending map patches) or go out as their own event."""
    game.add_event("GEYSER_SPLASH", {"x": x, "y": y}, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "GAS", "rate": 0.75, "x": x, "y": y}, floor_id=floor_id)
    _flood(game, floor, floor_id, x, y, patches)

    for dx, dy in _NEIGHBOURS8:
        ch = game._entity_at(floor, floor_id, x + dx, y + dy, exclude_id="")
        if ch is None or not ch.is_alive:
            continue
        if "FIERY" in (getattr(ch, "properties", None) or ()):
            _scalds(game, floor_id, ch, GEYSER_FIERY_DAMAGE_FACTOR)
        if ch.is_alive:
            remove_buff(ch.buffs, "burning")
            throw_past(game, floor, floor_id, ch, (x, y), GEYSER_KNOCKBACK_POWER, True, True, game.add_event)
        _settle(game, floor, floor_id, ch, source_id)

    ch = game._entity_at(floor, floor_id, x, y, exclude_id="")
    if ch is not None and ch.is_alive:
        _knock_center(game, floor, floor_id, x, y, ch, center_knock, source_id)


def brew_knock_direction(game, floor, floor_id: int, thrower, cell: Tuple[int, int]) -> Optional[Tuple[int, int]]:
    """`AquaBrew.shatter`: the cell just past the target on the line from the thrower."""
    from app.engine.systems.spd_ballistica import char_lookup
    if (thrower.pos.x, thrower.pos.y) == cell:
        return None
    aim = Ballistica((thrower.pos.x, thrower.pos.y), cell, STOP_TARGET, floor, char_lookup(game, floor, floor_id))
    return aim.path[aim.dist + 1] if len(aim.path) > aim.dist + 1 else None
