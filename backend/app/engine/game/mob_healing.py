# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/buffs/Healing.java` for characters without the hero's
own heal fields (`Player.set_heal`): the heal arrives over time, each turn
`clamp(round(left * percent) + flat, 1, left)`, until what is left runs out."""

import math

from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.game.constants import PERMANENT_BUFF_DURATION, TICKS_PER_TURN


def _max_hp(entity) -> int:
    return entity.get_total_max_hp() if hasattr(entity, "get_total_max_hp") else entity.max_hp


def set_heal(entity, amount: int, percent_per_tick: float, flat_per_tick: float) -> None:
    """`Buff.affect(ch, Healing.class).setHeal(...)`: sources combine the best of each property."""
    buff = get_buff(entity.buffs, "mob_healing")
    if buff is None:
        buff = add_buff(entity.buffs, "mob_healing", duration=PERMANENT_BUFF_DURATION, level=1, stack_mode="extend")
        buff.state.ticks = TICKS_PER_TURN - 1
    state = buff.state
    state.left = max(state.left, float(amount))
    state.percent = max(state.percent, percent_per_tick)
    state.flat = max(state.flat, flat_per_tick)


def tick_healing(game, entity, floor_id: int) -> None:
    """`Healing.act`: one heal per whole SPD turn."""
    buff = get_buff(entity.buffs, "mob_healing")
    if buff is None:
        return
    state = buff.state
    state.ticks += game.sim_ticks
    while state.ticks >= TICKS_PER_TURN:
        state.ticks -= TICKS_PER_TURN
        if not entity.is_alive or state.left <= 0:
            remove_buff(entity.buffs, "mob_healing")
            return
        heal = int(min(max(1, math.floor(state.left * state.percent + 0.5) + state.flat), state.left))
        max_hp = _max_hp(entity)
        if entity.hp < max_hp:
            entity.hp = min(max_hp, entity.hp + heal)
        game.add_event("HEAL", {"target": entity.id, "amount": heal, "x": entity.pos.x, "y": entity.pos.y},
                       floor_id=floor_id)
        state.left -= heal
        if state.left <= 0:
            remove_buff(entity.buffs, "mob_healing")
            return
