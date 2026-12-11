# Copyright (C) 2026 ArtemNikov
#
"""Shadow Clone behaviour: SPD `DirectableAlly`'s Wandering and Hunting
states. The clone fights whatever it sees, unless it was told to hold a cell
it can still reach, and otherwise follows its hero (moving two tiles at a time
while it is returning)."""
from __future__ import annotations

import time
from collections import deque
from typing import Optional

from app.engine.entities.base import Position, is_hostile
from app.engine.entities.mobs import ShadowClone
from app.engine.game.boss_targets import player_fov
from app.engine.game.constants import AUTO_MOVE_INTERVAL, SHADOW_CLONE_RETURN_SPEED


def _sign(a: int, b: int) -> int:
    return (b > a) - (b < a)


_NEIGHBOURS8 = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))
_SEARCH_LIMIT = 600


def _next_step(game, clone: ShadowClone, floor, floor_id: int, goal: Position):
    """First step of the shortest walk to `goal` around the characters in the
    way (SPD `Dungeon.findStep` treats other characters as blocked)."""
    flags = floor.flags
    occupied = {(m.pos.x, m.pos.y) for m in floor.mobs.values() if m.is_alive and m.id != clone.id}
    occupied |= {(p.pos.x, p.pos.y) for p in game._players_on_floor(floor_id) if p.is_alive}
    goal_cell = (goal.x, goal.y)
    occupied.discard(goal_cell)
    start = (clone.pos.x, clone.pos.y)
    first = {start: None}
    queue = deque([start])
    while queue and len(first) < _SEARCH_LIMIT:
        x, y = queue.popleft()
        if (x, y) == goal_cell:
            return first[(x, y)]
        for dx, dy in _NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in first or (nx, ny) in occupied or not (0 <= nx < floor.width and 0 <= ny < floor.height):
                continue
            if not (flags.passable[ny][nx] or (clone.flying and flags.avoid[ny][nx])):
                continue
            if dx and dy and not (flags.passable[y][x + dx] and flags.passable[y + dy][x]):
                continue
            first[(nx, ny)] = first[(x, y)] or (dx, dy)
            queue.append((nx, ny))
    return None


def _step(game, clone: ShadowClone, floor, floor_id: int, goal: Position) -> bool:
    """`Mob.getCloser`: take one step toward `goal`; False when none is possible."""
    before = (clone.pos.x, clone.pos.y)
    step = _next_step(game, clone, floor, floor_id, goal)
    if step:
        game.move_entity(clone.id, step[0], step[1])
    return (clone.pos.x, clone.pos.y) != before


def _visible_enemy(game, clone: ShadowClone, floor, floor_id: int):
    """`Mob.chooseEnemy` for an intelligent ally: the directed target while it
    stays in sight, else the nearest visible enemy."""
    enemies = [m for m in floor.mobs.values() if m.is_alive and is_hostile(clone, m)]
    enemies.extend(
        p for p in game._players_on_floor(floor_id)
        if p.is_alive and not p.is_downed and is_hostile(clone, p) and p.invisible == 0
    )
    seen = [e for e in enemies if game._is_in_los(clone.pos, e.pos, floor_id=floor_id)]
    directed = next((e for e in seen if e.id == clone.directed_target_id), None)
    if directed is not None:
        return directed
    clone.directed_target_id = None
    return min(seen, key=lambda e: game._get_distance(clone.pos, e.pos), default=None)


def _can_attack(game, clone: ShadowClone, enemy) -> bool:
    return game._get_distance(clone.pos, enemy.pos) <= clone.attack_range


def _wander(game, clone: ShadowClone, owner, floor, floor_id: int) -> None:
    """`DirectableAlly.Wandering` without an enemy to fight: go to the cell it
    was told to defend, or back to the hero."""
    if clone.defend_pos is not None:
        goal = Position(x=clone.defend_pos[0], y=clone.defend_pos[1])
        if (clone.pos.x, clone.pos.y) != clone.defend_pos and not _step(game, clone, floor, floor_id, goal):
            if clone.moving_to_defend:
                clone.defend_pos = (clone.pos.x, clone.pos.y)
        if (clone.pos.x, clone.pos.y) == clone.defend_pos:
            clone.moving_to_defend = False
    elif game._get_distance(clone.pos, owner.pos) > 1:
        _step(game, clone, floor, floor_id, owner.pos)


def _returning(game, clone: ShadowClone, owner) -> bool:
    return (not clone.hunting and clone.defend_pos is None
            and game._get_distance(clone.pos, owner.pos) > 1)


def _attack(game, clone: ShadowClone, enemy, now: float) -> None:
    clone.last_attack_time = now - clone.attack_cooldown
    game.move_entity(clone.id, _sign(clone.pos.x, enemy.pos.x), _sign(clone.pos.y, enemy.pos.y))


def update_shadow_clone(game, clone: ShadowClone, floor, floor_id: int) -> None:
    owner: Optional[object] = game.players.get(clone.owner_id or "")
    if owner is None or not owner.is_alive or owner.floor_id != floor_id:
        return
    clone.speed = SHADOW_CLONE_RETURN_SPEED if _returning(game, clone, owner) else 1.0
    move_times = getattr(game, "_ally_move_times", None)
    if move_times is None:
        move_times = game._ally_move_times = {}
    now = time.time()
    if now - move_times.get(clone.id, 0.0) < AUTO_MOVE_INTERVAL / clone.speed:
        return

    enemy = _visible_enemy(game, clone, floor, floor_id)
    holding = (
        clone.defend_pos is not None and clone.defend_pos in player_fov(game, owner)
        and enemy is not None and not _can_attack(game, clone, enemy)
    )
    if enemy is not None and not clone.moving_to_defend and (
            clone.defend_pos is None or clone.defend_pos not in player_fov(game, owner)
            or _can_attack(game, clone, enemy)):
        clone.hunting = True
    if enemy is None or holding:
        clone.hunting = False

    move_times[clone.id] = now
    if not clone.hunting:
        _wander(game, clone, owner, floor, floor_id)
    elif _can_attack(game, clone, enemy):
        clone.speed = 1.0
        _attack(game, clone, enemy, now)
    else:
        clone.speed = 1.0
        _step(game, clone, floor, floor_id, enemy.pos)
