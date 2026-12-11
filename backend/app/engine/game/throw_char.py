# Copyright (C) 2026 ArtemNikov
#
"""Port of `WandOfBlastWave.throwChar`: a character is thrown along a `Ballistica`."""

from typing import Callable, Optional

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import EntityType, Position, normal_int_range
from app.engine.entities.buffs import break_stationary_plant_buffs, is_rooted
from app.engine.systems.spd_ballistica import MAGIC_BOLT, PROJECTILE, STOP_TARGET, WONT_STOP, Ballistica, char_lookup


def throw_char(game, floor, floor_id: int, char, trajectory, power: int, close_doors: bool,
               collide_dmg: bool, add_event: Optional[Callable] = None) -> bool:
    """Throws `char` up to `power` cells along `trajectory` (a `Ballistica`); it stops short of a
    character in its way. A throw cut short by the trajectory's collision hurts and paralyses it.
    Returns whether it moved."""
    if getattr(char, "type", None) == EntityType.BOSS:
        power = (power + 1) // 2
    dist = min(trajectory.dist, power)
    collided = dist == trajectory.dist
    if dist <= 0 or is_rooted(char) or "IMMOVABLE" in (getattr(char, "properties", None) or ()):
        return False

    occupied = {(m.pos.x, m.pos.y) for m in floor.mobs.values() if m.is_alive and m.id != char.id}
    if game is not None:
        occupied.update((p.pos.x, p.pos.y) for p in game._players_on_floor(floor_id)
                        if p.is_alive and p.id != char.id)
    if trajectory.path[dist] in occupied:
        dist -= 1
        collided = True
    if dist <= 0:
        return False

    old_x, old_y = char.pos.x, char.pos.y
    new_x, new_y = trajectory.path[dist]
    char.pos = Position(x=new_x, y=new_y)
    break_stationary_plant_buffs(char)
    if add_event:
        add_event("PUSH", {"target": char.id, "x": new_x, "y": new_y}, floor_id=floor_id)
    if collided and collide_dmg:
        char.take_damage(normal_int_range(dist, 2 * dist))
        if char.is_alive:
            char.add_buff("paralysis", duration=1.0 + dist / 2.0, level=1, stack_mode="extend")
    if close_doors and floor.grid[old_y][old_x] == TileType.OPEN_DOOR:
        floor.grid[old_y][old_x] = TileType.DOOR
        floor.rebuild_flags()
        if add_event:
            add_event("MAP_PATCH", {"tiles": [{"x": old_x, "y": old_y, "tile": TileType.DOOR}]}, floor_id=floor_id)
    if char.is_alive:
        _occupy_cell(game, floor, floor_id, char)
    return True


def _occupy_cell(game, floor, floor_id: int, char) -> None:
    """`Level.occupyCell`: the thrown character presses the plant or trap where it lands."""
    if game is None:
        from app.engine.game.terrain_effects import press_cell
        press_cell(floor, (char.pos.x, char.pos.y), char)
        return
    game._process_cell_press(floor, char, floor_id)
    game._trigger_trap_if_needed(floor, char, floor_id)


def _finder(game, floor, floor_id: int):
    """`Actor.findChar` for a `Ballistica`: the floor's live characters."""
    if game is not None:
        return char_lookup(game, floor, floor_id)
    occupied = {(m.pos.x, m.pos.y): m for m in floor.mobs.values() if m.is_alive}
    return lambda x, y: occupied.get((x, y))


def throw_trajectory(game, floor, floor_id: int, char, dst, params: int = MAGIC_BOLT):
    """`new Ballistica(ch.pos, dst, params)` over the floor's live characters."""
    return Ballistica((char.pos.x, char.pos.y), dst, params, floor, _finder(game, floor, floor_id))


def throw_along(game, floor, floor_id: int, char, dst, power: int, close_doors: bool, collide_dmg: bool,
                add_event: Optional[Callable] = None, params: int = MAGIC_BOLT):
    """`throwChar(ch, new Ballistica(ch.pos, dst, params), ...)`; returns the trajectory."""
    trajectory = throw_trajectory(game, floor, floor_id, char, dst, params)
    throw_char(game, floor, floor_id, char, trajectory, power, close_doors, collide_dmg, add_event)
    return trajectory


def throw_past(game, floor, floor_id: int, char, src, power: int, close_doors: bool, collide_dmg: bool,
               add_event: Optional[Callable] = None):
    """Elastic's throw: trace `src` -> `char` (extended past it), keep the part beyond `char`, and throw
    it along that. Returns the trajectory."""
    finder = _finder(game, floor, floor_id)
    to_target = Ballistica(src, (char.pos.x, char.pos.y), STOP_TARGET, floor, finder)
    trajectory = Ballistica(to_target.collision_pos, to_target.path[-1], PROJECTILE, floor, finder)
    throw_char(game, floor, floor_id, char, trajectory, power, close_doors, collide_dmg, add_event)
    return trajectory


def throw_away_wont_stop(game, floor, floor_id: int, char, src, power: int, close_doors: bool,
                         collide_dmg: bool, add_event: Optional[Callable] = None):
    """Elemental Strike / Blast: throw `char` to the far end of the line from `src` through it."""
    aim = Ballistica(src, (char.pos.x, char.pos.y), WONT_STOP, floor)
    return throw_along(game, floor, floor_id, char, aim.collision_pos, power, close_doors, collide_dmg,
                       add_event)
