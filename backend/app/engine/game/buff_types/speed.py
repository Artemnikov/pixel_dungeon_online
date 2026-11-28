# Copyright (C) 2026 ArtemNikov
#
"""Buffs that scale `Char.speed()` / `Char.spend()` time."""

from dataclasses import dataclass

from app.engine.entities.buff_type import BuffType, register
from app.engine.game.constants import GREATER_HASTE_SPEED


class _SpeedMultiplier(BuffType):
    factor = 1.0

    def speed_factor(self, entity, buff):
        return self.factor


for _priority, (_key, _factor, _aliases) in enumerate((
    ("cripple", 0.5, ("crippled",)),
    ("stamina", 1.5, ()),
    ("adrenaline", 2.0, ()),
    ("haste", 3.0, ()),
    ("dread", 2.0, ()),
)):
    register(type(f"{_key.title()}Buff", (_SpeedMultiplier,), {
        "key": _key, "factor": _factor, "priority": _priority, "aliases": _aliases,
    }))


@dataclass(slots=True)
class NaturesPowerState:
    extensions: int = 0


@register
class NaturesPower(BuffType):
    """Hero.speed: `2 + 0.25 * GrowingPower` while Nature's Power lasts."""
    key = "natures_power"
    priority = 10
    State = NaturesPowerState

    def speed_factor(self, entity, buff):
        from app.engine.game.huntress_armor_abilities import natures_power_speed
        return natures_power_speed(entity)


@register
class GreaterHaste(BuffType):
    key = "greater_haste"
    priority = 11
    hook_priority = {"player_turn": 2}

    def speed_factor(self, entity, buff):
        return GREATER_HASTE_SPEED

    def player_turn(self, game, player, buff):
        """GreaterHaste.act: one charge per turn as well."""
        from app.engine.game.greater_haste import spend_greater_haste
        spend_greater_haste(player)


@register
class Slow(BuffType):
    key = "slow"
    state_effect = "chilled"

    def time_scale(self, entity, buff):
        return 0.5


@register
class Ascension(BuffType):
    """AscensionChallenge.modifyHeroSpeed: at 6+ curse stacks (buff level is
    stacks*2) speed is halved and capped at 1, applied last."""
    key = "ascension"

    def clamp_speed(self, entity, buff, speed):
        if buff.level >= 12:
            return min(speed / 2.0, 1.0)
        return speed
