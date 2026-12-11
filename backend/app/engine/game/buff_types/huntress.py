# Copyright (C) 2026 ArtemNikov
#
"""Huntress buffs (actors/hero/Talent.java trackers and counters, actors/buffs/
SnipersMark.java, actors/buffs/RevealedArea.java)."""

from dataclasses import dataclass

from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import add_buff, get_buff
from app.engine.game.buff_types.rogue import CounterState
from app.engine.game.constants import PERMANENT_BUFF_DURATION, SPIRIT_BLADES_FULL_POWER_BONUS, SPIRIT_BLADES_MAX_POINTS

NATURE_BERRIES_DROPPED = "nature_berries_dropped"
REJUVENATING_STEPS_FURROW = "rejuvenating_steps_furrow"
REJUVENATING_STEPS_COOLDOWN = "rejuvenating_steps_cooldown"
FOLLOWUP_STRIKE_TRACKER = "followup_strike_tracker"
SEER_SHOT_COOLDOWN = "seer_shot_cooldown"
REVEALED_AREA = "revealed_area"
SNIPERS_MARK = "snipers_mark"
SPIRIT_BLADES_TRACKER = "spirit_blades_tracker"


@register
class NatureBerriesDropped(BuffType):
    """`Talent.NatureBerriesDropped`: how many berries Nature's Bounty has
    dropped for this hero."""

    key = NATURE_BERRIES_DROPPED
    State = CounterState


@register
class RejuvenatingStepsFurrow(BuffType):
    """`Talent.RejuvenatingStepsFurrow`: how much high grass Rejuvenating Steps
    has grown for this hero."""

    key = REJUVENATING_STEPS_FURROW
    State = CounterState


@register
class RejuvenatingStepsCooldown(BuffType):
    key = REJUVENATING_STEPS_COOLDOWN


@register
class FollowupStrikeTracker(BuffType):
    """`Talent.FollowupStrikeTracker`: the foe a thrown weapon marked (its id is the buff's `source_id`)."""

    key = FOLLOWUP_STRIKE_TRACKER


@register
class SeerShotCooldown(BuffType):
    key = SEER_SHOT_COOLDOWN


@dataclass(slots=True)
class RevealedAreaState:
    depth: int = 0
    x: int = 0
    y: int = 0


@register
class RevealedArea(BuffType):
    """`RevealedArea`: the cell a Seer Shot lit up, on its floor."""

    key = REVEALED_AREA
    State = RevealedAreaState


@dataclass(slots=True)
class SnipersMarkState:
    bonus: float = 0.0


@register
class SnipersMark(BuffType):
    """`SnipersMark`: the foe (`source_id`) the Sniper's next Spirit Bow shot
    can take aim at, and the damage bonus it carries."""

    key = SNIPERS_MARK
    State = SnipersMarkState


def counter(entity, key: str) -> int:
    buff = get_buff(entity.buffs, key)
    return 0 if buff is None else buff.state.count


def count_up(entity, key: str, amount: int) -> int:
    """`CounterBuff.countUp`."""
    buff = add_buff(entity.buffs, key, PERMANENT_BUFF_DURATION, stack_mode="extend")
    buff.state.count += amount
    return buff.state.count


@register
class SpiritBladesTracker(BuffType):
    """`Talent.SpiritBladesTracker`: a Spectral Blade is procing the Spirit Bow's
    enchantment; at +4 the enchantment is 10% stronger (`Weapon.Enchantment.genericProcChanceMultiplier`)."""

    key = SPIRIT_BLADES_TRACKER

    def enchant_factor(self, attacker, buff, chance):
        if buff.level == SPIRIT_BLADES_MAX_POINTS:
            return chance + SPIRIT_BLADES_FULL_POWER_BONUS
        return chance
