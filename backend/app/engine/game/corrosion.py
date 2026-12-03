# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/buffs/Corrosion.java`.

`set(duration, damage)` keeps the longer duration and the higher damage; a
fresh buff starts at 1 damage. Each turn it deals `(int) damage`, then damage
grows by 1 until `scalingDepth/2 + 2`, and by 0.5 after that.
"""

from app.engine.entities.buffs import add_buff, get_buff


def apply_corrosion(entity, duration: float, damage: float = 0.0) -> None:
    fresh = get_buff(entity.buffs, "corrosion") is None
    buff = add_buff(entity.buffs, "corrosion", duration=duration, level=1, stack_mode="extend")
    if buff is None:
        return
    state = buff.state
    if fresh:
        state.damage = 1.0
    if state.damage < damage:
        state.damage = float(damage)
    buff.level = int(state.damage)


def corrosion_turn_damage(buff, scaling_depth: int) -> int:
    """Damage for this turn, then ramp (Corrosion.act)."""
    state = buff.state
    if state.damage <= 0:
        state.damage = 1.0
    dmg = int(state.damage)
    if state.damage < scaling_depth // 2 + 2:
        state.damage += 1.0
    else:
        state.damage += 0.5
    buff.level = int(state.damage)
    return dmg
