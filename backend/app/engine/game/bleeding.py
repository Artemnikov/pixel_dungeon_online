# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/buffs/Bleeding.java`.

`set(level)` only ever raises the level. Once per SPD turn the level decays to
`NormalFloat(level / 2, level)` and `round(level)` damage is dealt; at zero the
buff detaches. The buff's `level` is the rounded SPD level shown on the
indicator; its `state.level` keeps the float.
"""

from app.engine.entities.base import is_immune, normal_float
from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.game.constants import BLEEDING_BUFF_DURATION, TICKS_PER_TURN
from app.engine.game.dot_death import finish_dot_kill


def bleeding_level(entity) -> float:
    buff = get_buff(entity.buffs, "bleeding")
    return buff.state.level if buff is not None else 0.0


def apply_bleeding(entity, level: float) -> None:
    """`Buff.affect(target, Bleeding.class).set(level)`."""
    if level <= 0 or is_immune(entity, "bleeding"):
        return
    buff = get_buff(entity.buffs, "bleeding")
    current = buff.state.level if buff is not None else 0.0
    new_level = max(current, float(level))
    fresh = buff is None
    buff = add_buff(entity.buffs, "bleeding", duration=BLEEDING_BUFF_DURATION,
                    level=max(1, round(new_level)), stack_mode="extend")
    if buff is None:
        return
    if fresh:
        buff.state.ticks = TICKS_PER_TURN - 1
    buff.state.level = new_level
    buff.level = max(1, round(new_level))


def _detach(entity) -> None:
    remove_buff(entity.buffs, "bleeding")


def tick_bleeding(game, entity, floor_id) -> None:
    """Advance the bleed by this call's ticks, acting once per whole SPD turn."""
    buff = get_buff(entity.buffs, "bleeding")
    if buff is None:
        return
    state = buff.state
    if state.level <= 0:
        state.level = float(max(1, buff.level))
    buff.remaining = max(buff.remaining, BLEEDING_BUFF_DURATION / 2)
    state.ticks += game.sim_ticks
    while state.ticks >= TICKS_PER_TURN:
        state.ticks -= TICKS_PER_TURN
        if not entity.is_alive:
            _detach(entity)
            return
        state.level = normal_float(state.level / 2.0, state.level)
        dmg = round(state.level)
        if dmg <= 0:
            _detach(entity)
            return
        buff.level = dmg
        hurt = getattr(entity, "take_bleed_damage", None) or entity.take_damage
        taken = hurt(dmg)
        game.add_event("DAMAGE", {"target": entity.id, "amount": taken if isinstance(taken, int) else dmg,
                                  "bleed": True}, floor_id=floor_id)
        if not entity.is_alive:
            source = buff.source_id or ""
            _detach(entity)
            if getattr(entity, "type", None) != "player":
                finish_dot_kill(game, entity, floor_id, source)
                if source.startswith("harvest:") and source[8:] in game.players:
                    game.players[source[8:]].talents.fire("on_ability_kill", game, entity)
            return
