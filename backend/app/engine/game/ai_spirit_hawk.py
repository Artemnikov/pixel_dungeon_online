# Copyright (C) 2026 ArtemNikov
#
"""Spirit Hawk behaviour: SPD `DirectableAlly` with `attacksAutomatically = false`.

The hawk follows its hero (or goes to the cell it was told to defend) and only
fights the foe it was directed at, chasing it while it stays in the hawk's own
sight. It counts its 100 turns down as it acts and dies when they are spent."""
from __future__ import annotations

import time
from typing import Optional

from app.engine.entities.base import Position, is_hostile
from app.engine.entities.mobs import HawkAlly
from app.engine.game.ai_shadow_clone import _attack, _can_attack, _step
from app.engine.game.ai_spd_common import attack_delay, turn_move_cost
from app.engine.game.constants import AUTO_MOVE_INTERVAL, GAME_MODE_TURNBASED, TIME_TO_IDLE
from app.engine.game.spirit_hawk import move_speed, view_distance


def _directed_enemy(game, hawk: HawkAlly, floor, floor_id: int):
    """`Mob.chooseEnemy` for the hawk: the foe it was directed at, while it lives
    and is in the hawk's sight."""
    if hawk.directed_target_id is None:
        return None
    enemy = floor.mobs.get(hawk.directed_target_id) or next(
        (p for p in game._players_on_floor(floor_id) if p.id == hawk.directed_target_id), None)
    if enemy is None or not enemy.is_alive or not is_hostile(hawk, enemy) or getattr(enemy, "invisible", 0) > 0:
        return None
    return enemy


def _sees(game, hawk: HawkAlly, floor_id: int, enemy) -> bool:
    return game._is_in_los(hawk.pos, enemy.pos, floor_id=floor_id, distance=game._view_distance(hawk))


def _expire(game, hawk: HawkAlly, floor, floor_id: int) -> None:
    """`HawkAlly.act`: with no time left the hawk dies."""
    hawk.take_damage(hawk.hp)
    hawk.is_alive = False
    game.add_event("DEATH", {"target": hawk.id}, floor_id=floor_id)
    game.handle_mob_death(hawk, floor, floor_id)


def _wander(game, hawk: HawkAlly, owner, floor, floor_id: int) -> None:
    """`DirectableAlly.Wandering` with nothing to attack: go to the cell it was
    told to defend, or back to the hero."""
    if hawk.defend_pos is not None:
        goal = Position(x=hawk.defend_pos[0], y=hawk.defend_pos[1])
        if (hawk.pos.x, hawk.pos.y) != hawk.defend_pos and not _step(game, hawk, floor, floor_id, goal):
            if hawk.moving_to_defend:
                hawk.defend_pos = (hawk.pos.x, hawk.pos.y)
        if (hawk.pos.x, hawk.pos.y) == hawk.defend_pos:
            hawk.moving_to_defend = False
    elif game._get_distance(hawk.pos, owner.pos) > 1:
        _step(game, hawk, floor, floor_id, owner.pos)


def _hunt(game, hawk: HawkAlly, floor, floor_id: int, enemy, now: float) -> None:
    """`Mob.Hunting`: strike an adjacent foe, close on one in sight, and give up on
    one that is lost once its last known cell is reached."""
    if enemy is not None and hawk.last_target_pos is None:
        hawk.last_target_pos = (enemy.pos.x, enemy.pos.y)
    if enemy is not None and _sees(game, hawk, floor_id, enemy):
        hawk.last_target_pos = (enemy.pos.x, enemy.pos.y)
        if _can_attack(game, hawk, enemy):
            _attack(game, hawk, enemy, now)
        else:
            _step(game, hawk, floor, floor_id, enemy.pos)
        return
    goal = hawk.last_target_pos
    if goal is None or (hawk.pos.x, hawk.pos.y) == goal or not _step(
            game, hawk, floor, floor_id, Position(x=goal[0], y=goal[1])):
        hawk.hunting = False
        hawk.directed_target_id = None
        hawk.last_target_pos = None


def update_spirit_hawk(game, hawk: HawkAlly, floor, floor_id: int) -> None:
    owner: Optional[object] = game.players.get(hawk.owner_id or "")
    if owner is None or not owner.is_alive or owner.floor_id != floor_id:
        return
    hawk.owner_ref = owner
    hawk.speed = move_speed(owner)
    hawk.view_distance = view_distance(owner)
    turn_based = getattr(game, "game_mode", None) == GAME_MODE_TURNBASED
    now = time.time()
    if not turn_based:
        if hawk.last_tick:
            hawk.time_remaining -= now - hawk.last_tick
        hawk.last_tick = now
    if hawk.time_remaining <= 0:
        _expire(game, hawk, floor, floor_id)
        return

    move_times = getattr(game, "_ally_move_times", None)
    if move_times is None:
        move_times = game._ally_move_times = {}
    if now - move_times.get(hawk.id, 0.0) < AUTO_MOVE_INTERVAL / hawk.speed:
        return
    move_times[hawk.id] = now

    before_pos = (hawk.pos.x, hawk.pos.y)
    before_attack = hawk.last_attack_time
    enemy = _directed_enemy(game, hawk, floor, floor_id)
    if hawk.directed_target_id is not None and enemy is None:
        hawk.hunting = False
        hawk.directed_target_id = None
    if hawk.hunting:
        _hunt(game, hawk, floor, floor_id, enemy, now)
    else:
        _wander(game, hawk, owner, floor, floor_id)

    if turn_based:
        if (hawk.pos.x, hawk.pos.y) != before_pos:
            spent = turn_move_cost(hawk)
        elif hawk.last_attack_time != before_attack:
            spent = attack_delay(hawk)
        else:
            spent = TIME_TO_IDLE
        hawk.time_remaining -= spent
