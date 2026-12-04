"""Warrior talents (SPD `Talent` warrior entries and their call sites)."""

import math

from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register
from app.engine.game.constants import STRONGMAN_BASE_BONUS, STRONGMAN_BONUS_PER_POINT


@register
class Strongman(TalentType):
    """SPD Hero.STR: + floor(STR * (0.03 + 0.05 * points))."""

    key = Talent.STRONGMAN

    def strength(self, hero, pts, bonus, base):
        return bonus + math.floor(base * (STRONGMAN_BASE_BONUS + STRONGMAN_BONUS_PER_POINT * pts))
