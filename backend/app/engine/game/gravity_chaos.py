# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `GravityChaosTracker` (cursed wand "gravity chaos").

For `NormalIntRange(30, 70)` pushes, every 1-3 turns every character on the
floor is thrown 3 tiles in one shared random direction (immovable ones
excepted, and allies when the wand was positive-only). Characters further
along the push move first, standing in for SPD's re-push of blocked chars.
"""

import random

from app.engine.entities.base import normal_int_range
from app.engine.entities.buffs import add_buff, get_buff, remove_buff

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
    from app.engine.entities.wands.base import knockback_char
    floor = game._get_or_create_floor(player.floor_id)
    dx, dy = random.choice(_NEIGHBOURS8)
    positive_only = buff.source_id == "positive"
    chars = [p for p in game.players.values() if p.is_alive and p.floor_id == player.floor_id]
    chars += [m for m in floor.mobs.values() if m.is_alive]
    chars = [c for c in chars if "IMMOVABLE" not in (getattr(c, "properties", None) or [])
             and not (positive_only and getattr(c, "faction", None) == player.faction)]
    chars.sort(key=lambda c: -(c.pos.x * dx + c.pos.y * dy))
    for ch in chars:
        if getattr(ch, "ai_state", None) == "sleeping":
            ch.ai_state = "wandering"
        knockback_char(floor, ch, dx, dy, 3, damage_on_collision=False,
                       add_event=game.add_event, floor_id=player.floor_id)
    buff.level -= 1
    if buff.level <= 0:
        remove_buff(player.buffs, "gravity_chaos")
        game.add_event("PLAY_SOUND", {"sound": "DEGRADE"}, player_id=player.id)
        return
    buff.state.wait = random.randint(1, 3) - 1
