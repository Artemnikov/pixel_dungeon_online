# Copyright (C) 2026 ArtemNikov
#
"""Port of `WandOfBlastWave.throwChar`: a character is thrown along a `Ballistica`."""

from typing import Callable, Optional

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import EntityType, Position, normal_int_range
from app.engine.entities.buffs import break_stationary_plant_buffs, is_rooted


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
