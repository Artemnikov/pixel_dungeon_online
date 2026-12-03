# Copyright (C) 2026 ArtemNikov
#
"""SPD `Char.speed()` buff multipliers and `Char.spend()` time scale, shared
by heroes and mobs in both game modes."""

from app.engine.entities.buff_type import buff_type
from app.engine.entities.buffs import buff_hooks, get_buff


def chill_speed_factor(entity) -> float:
    """`Chill.speedFactor()`."""
    chill = get_buff(getattr(entity, "buffs", None), "chill")
    if chill is None:
        return 1.0
    return buff_type("chill").time_scale(entity, chill)


def time_scale(entity) -> float:
    """`Char.spend`: Slow halves the time scale; Chill (which does not stack
    with Slow, and never goes below Slow's 0.5) scales it by its speed factor.
    Time spent is `time / scale`."""
    scale = 1.0
    for _p, _s, bt, buff in buff_hooks(entity, "time_scale"):
        scale = min(scale, bt.time_scale(entity, buff))
    return scale


def buff_speed_multiplier(entity) -> float:
    """The buff part of `Char.speed()`."""
    speed = 1.0
    for _p, _s, bt, buff in buff_hooks(entity, "speed_factor"):
        speed *= bt.speed_factor(entity, buff)
    return speed
