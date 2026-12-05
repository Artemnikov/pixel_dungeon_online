# Copyright (C) 2026 ArtemNikov
#
"""How an ally walks toward a cell (SPD `Mob.getCloser` -> `Dungeon.findPath`
-> `PathFinder.find`): characters the ally can see block the way, except the
one standing on the goal; a goal next to the ally is stepped into directly."""

from typing import List, Optional, Tuple

from app.engine.game.constants import ALLY_HUNTING_DETOUR_FACTOR
from app.engine.mechanics.spd_pathfinder import find_path


def _walkable(floor, ally) -> List[bool]:
    """`Dungeon.findPassable` without characters: avoid-cells too for a flier, open space for a large mob."""
    flags = floor.flags
    flying = bool(getattr(ally, "flying", False))
    large = "LARGE" in getattr(ally, "properties", [])
    grid = []
    for y in range(floor.height):
        for x in range(floor.width):
            ok = flags.passable[y][x] or (flying and flags.avoid[y][x])
            grid.append(bool(ok and (not large or flags.open_space[y][x])))
    return grid


def _pathable(floor, ally, x: int, y: int) -> bool:
    """`Mob.cellIsPathable`."""
    flags = floor.flags
    return bool(flags.passable[y][x] or (getattr(ally, "flying", False) and flags.avoid[y][x]))


def ally_step_to(game, ally, floor, floor_id: int, goal, hunting: bool = False) -> Optional[Tuple[int, int]]:
    """`Mob.getCloser(goal)`: the (dx, dy) of the ally's next step, or None to wait."""
    if floor.flags is None:
        floor.rebuild_flags()
    ax, ay = ally.pos.x, ally.pos.y
    if (ax, ay) == (goal.x, goal.y):
        return None
    if max(abs(goal.x - ax), abs(goal.y - ay)) == 1:
        return (goal.x - ax, goal.y - ay) if _pathable(floor, ally, goal.x, goal.y) else None

    w = floor.width
    walkable = _walkable(floor, ally)
    seen = set(game.get_visible_tiles(ally.pos, radius=game._view_distance(ally), floor_id=floor_id))
    chars = [m for m in floor.mobs.values() if m.is_alive and m.id != ally.id]
    chars.extend(p for p in game._players_on_floor(floor_id) if p.is_alive)
    blocked = walkable[:]
    for c in chars:
        if (c.pos.x, c.pos.y) in seen:
            blocked[c.pos.x + c.pos.y * w] = False
    frm, to = ax + ay * w, goal.x + goal.y * w
    path = find_path(w, floor.height, frm, to, blocked)
    if hunting:
        ignoring = find_path(w, floor.height, frm, to, walkable)
        if ignoring and (path is None or len(path) > ALLY_HUNTING_DETOUR_FACTOR * len(ignoring)):
            path = ignoring
            if not _pathable(floor, ally, path[0] % w, path[0] // w):
                return None
    if not path:
        return None
    return (path[0] % w - ax, path[0] // w - ay)
