"""Cleric talents (SPD `Talent` entries and their call sites)."""

from app.engine.entities.buffs import add_buff
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register


@register
class SatiatedSpells(TalentType):
    key = Talent.SATIATED_SPELLS
    hook_priority = {"on_food_eaten": 7}

    def on_food_eaten(self, hero, pts, game, food_item):
        add_buff(hero.buffs, "satiated_spells_tracker", duration=999999.0, level=pts)


@register
class EnlighteningMeal(TalentType):
    key = Talent.ENLIGHTENING_MEAL
    hook_priority = {"on_food_eaten": 8}

    def on_food_eaten(self, hero, pts, game, food_item):
        tome = hero.get_holy_tome()
        if tome is not None:
            tome.direct_charge((1.0 + pts) / 3.0)
