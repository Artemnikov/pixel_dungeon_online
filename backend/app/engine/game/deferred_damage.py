# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `Viscosity.DeferedDamage` as used by the Rusted Fist.

`extend(d)` pools damage; a fresh pool waits one turn (`postpone(TICK)`), then
every SPD turn releases `max(1, (int)(pool * 0.1))` until the pool is empty.
"""

from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.game.constants import DEFERRED_BUFF_DURATION, TICKS_PER_TURN
from app.engine.game.dot_death import finish_dot_kill

_BUFF = "deferred_damage"


def deferred_pool(entity) -> int:
    buff = get_buff(entity.buffs, _BUFF)
    return buff.state.pool if buff is not None else 0


def _sync_indicator(entity, buff) -> None:
    if buff.state.pool > 0:
        buff.level = buff.state.pool
        buff.remaining = DEFERRED_BUFF_DURATION
    else:
        remove_buff(entity.buffs, _BUFF)


def extend_deferred(entity, amount: int) -> None:
    pool = deferred_pool(entity)
    if amount <= 0 and pool > 0:
        return
    pool += max(0, int(amount))
    if pool <= 0:
        remove_buff(entity.buffs, _BUFF)
        return
    buff = add_buff(entity.buffs, _BUFF, duration=DEFERRED_BUFF_DURATION, level=pool, stack_mode="extend")
    if buff is None:
        return
    if buff.state.pool <= 0:
        buff.state.ticks = 0
    buff.state.pool = pool
    _sync_indicator(entity, buff)


def tick_deferred_damage(game, entity, floor_id) -> None:
    buff = get_buff(entity.buffs, _BUFF)
    if buff is None:
        return
    state = buff.state
    if state.pool <= 0:
        return
    state.ticks += game.sim_ticks
    while state.ticks >= TICKS_PER_TURN and state.pool > 0:
        state.ticks -= TICKS_PER_TURN
        if not entity.is_alive:
            state.pool = 0
            return
        release = max(1, int(state.pool * 0.1))
        hurt = getattr(entity, "take_deferred_damage", None) or entity.take_damage
        taken = hurt(release)
        state.pool -= release
        _sync_indicator(entity, buff)
        game.add_event("DAMAGE", {"target": entity.id, "amount": taken if isinstance(taken, int) else release,
                                  "deferred": True}, floor_id=floor_id)
        if not entity.is_alive:
            state.pool = 0
            if getattr(entity, "type", None) != "player":
                finish_dot_kill(game, entity, floor_id)
            return
    if state.pool <= 0:
        state.pool = 0
        state.ticks = 0
        _sync_indicator(entity, buff)
