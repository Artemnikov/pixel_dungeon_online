"""Cleric talents (SPD `Talent` entries and their call sites)."""

from app.engine.entities.buffs import add_buff
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register
from app.engine.game.eating_time import MealTalent
from app.engine.game.constants import (
    LIGHT_READING_RANKS,
    LIGHT_READING_UNEQUIPPED_RECHARGE,
)


@register
class SatiatedSpells(TalentType):
    key = Talent.SATIATED_SPELLS
    hook_priority = {"on_food_eaten": 7}

    def on_food_eaten(self, hero, pts, game, food_item):
        add_buff(hero.buffs, "satiated_spells_tracker", duration=999999.0, level=pts)


@register
class LightReading(TalentType):
    """The Holy Tome charges at up to 75% speed unequipped."""

    key = Talent.LIGHT_READING

    def unequipped_recharge(self, hero, pts, factor, artifact):
        if getattr(artifact, "kind", "") == "holy_tome":
            return factor + LIGHT_READING_UNEQUIPPED_RECHARGE * pts / LIGHT_READING_RANKS
        return factor


@register
class EnlighteningMeal(MealTalent):
    key = Talent.ENLIGHTENING_MEAL
    hook_priority = {"on_food_eaten": 8}

    def on_food_eaten(self, hero, pts, game, food_item):
        tome = hero.get_holy_tome()
        if tome is not None:
            tome.direct_charge((1.0 + pts) / 3.0)


@register
class SpiritForm(TalentType):
    """`Talent.onTalentUpgraded`: a Spirit Form lending a Ring of Might follows the new level."""

    key = Talent.SPIRIT_FORM

    def on_upgraded(self, hero, pts, game):
        hero.update_ht()
