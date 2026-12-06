# Copyright (C) 2026 ArtemNikov
#
"""`PotionOfDivineInspiration.DivineInspirationTracker` and `Hero.bonusTalentPoints`."""
from dataclasses import dataclass, field
from typing import Set

from app.engine.entities.buff_type import BuffType, register
from app.engine.game.constants import DIVINE_INSPIRATION_BONUS_POINTS, PERMANENT_BUFF_DURATION

DIVINE_INSPIRATION_TRACKER = "divine_inspiration_tracker"
TALENT_TIERS = (1, 2, 3, 4)


@dataclass(slots=True)
class DivineInspirationState:
    boosted: Set[int] = field(default_factory=set)


@register
class DivineInspirationTracker(BuffType):
    """The tiers the hero has already used a potion on; survives revival."""

    key = DIVINE_INSPIRATION_TRACKER
    State = DivineInspirationState


def is_boosted(hero, tier: int) -> bool:
    tracker = hero.buffs.get(DIVINE_INSPIRATION_TRACKER)
    return tracker is not None and tier in tracker.state.boosted


def enabled_tiers(hero) -> list:
    """The tiers a Potion of Divine Inspiration can still boost; empty when all are."""
    return [t for t in TALENT_TIERS if not is_boosted(hero, t)]


def set_boosted(hero, tier: int) -> None:
    from app.engine.entities.buffs import add_buff
    tracker = hero.buffs.get(DIVINE_INSPIRATION_TRACKER) or add_buff(
        hero.buffs, DIVINE_INSPIRATION_TRACKER, PERMANENT_BUFF_DURATION)
    tracker.state.boosted.add(tier)


def bonus_talent_points(hero, tier: int, unlocked: bool) -> int:
    """SPD `Hero.bonusTalentPoints`: two points in a boosted tier once it is unlocked."""
    return DIVINE_INSPIRATION_BONUS_POINTS if unlocked and is_boosted(hero, tier) else 0
