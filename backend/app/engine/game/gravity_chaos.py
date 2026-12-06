# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `GravityChaosTracker` (cursed wand "gravity chaos").

For `NormalIntRange(30, 70)` pushes, every 1-3 turns every character on the
floor is thrown 3 tiles in one shared random direction (immovable ones
excepted, and allies when the wand was positive-only). A character with another
right in its way waits, and is pushed again once the others have moved.
"""

import random

from app.engine.entities.base import normal_int_range
from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.systems.spd_ballistica import char_lookup

_NEIGHBOURS8 = ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1))
GRAVITY_CHAOS_DURATION = 1.0e9


def start_gravity_chaos(player, positive_only: bool) -> None:
    buff = add_buff(player.buffs, "gravity_chaos", duration=GRAVITY_CHAOS_DURATION,
                    level=normal_int_range(30, 70), source_id="positive" if positive_only else "")
    if buff is not None:
        buff.source_id = "positive" if positive_only else ""
        buff.state.wait = 0


def gravity_chaos_turn(game, player) -> None:
    buff = get_buff(player.buffs, "gravity_chaos")
    if buff is None:
        return
    if buff.state.wait > 0:
        buff.state.wait -= 1
        return
    floor = game._get_or_create_floor(player.floor_id)
    dx, dy = random.choice(_NEIGHBOURS8)
    positive_only = buff.source_id == "positive"
    chars = [p for p in game.players.values() if p.is_alive and p.floor_id == player.floor_id]
    chars += [m for m in floor.mobs.values() if m.is_alive]
    chars = [c for c in chars if "IMMOVABLE" not in (getattr(c, "properties", None) or [])
             and not (positive_only and getattr(c, "faction", None) == player.faction)]
    blocked = []
    for ch in chars:
        if getattr(ch, "ai_state", None) == "sleeping":
            ch.ai_state = "wandering"
        if not _push(game, floor, player.floor_id, ch, dx, dy):
            blocked.append(ch)
    while blocked:
        pushed = [ch for ch in blocked if _push(game, floor, player.floor_id, ch, dx, dy)]
        if not pushed:
            break
        blocked = [ch for ch in blocked if ch not in pushed]
    buff.level -= 1
    if buff.level <= 0:
        remove_buff(player.buffs, "gravity_chaos")
        game.add_event("PLAY_SOUND", {"sound": "DEGRADE"}, player_id=player.id)
        return
    buff.state.wait = random.randint(1, 3) - 1


def _push(game, floor, floor_id: int, ch, dx: int, dy: int) -> bool:
    """Throws `ch` three cells along `(dx, dy)`; False, without moving it, when a char stands right in its way."""
    from app.engine.game.throw_char import throw_char, throw_trajectory
    trajectory = throw_trajectory(game, floor, floor_id, ch, (ch.pos.x + dx, ch.pos.y + dy))
    if trajectory.dist == 1 and char_lookup(game, floor, floor_id)(*trajectory.collision_pos) is not None:
        return False
    throw_char(game, floor, floor_id, ch, trajectory, 3, False, False, game.add_event)
    return True
