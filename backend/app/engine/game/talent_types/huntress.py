"""Huntress talents (SPD `Talent` entries and their call sites)."""

from app.engine.entities.buffs import add_buff
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register
from app.engine.game.eating_time import MealTalent
from app.engine.game.constants import (
    FARSIGHT_VIEW_BONUS_PER_LEVEL,
    INVIGORATING_MEAL_BASE_DURATION,
    INVIGORATING_MEAL_DURATION_PER_LEVEL,
    REJUVENATING_STEPS_HEAL_PER_LEVEL,
)


@register
class InvigoratingMeal(MealTalent):
    key = Talent.INVIGORATING_MEAL
    hook_priority = {"on_food_eaten": 6}

    def on_food_eaten(self, hero, pts, game, food_item):
        duration = INVIGORATING_MEAL_BASE_DURATION + INVIGORATING_MEAL_DURATION_PER_LEVEL * pts
        add_buff(hero.buffs, "haste", duration=duration, level=1)


@register
class RejuvenatingSteps(TalentType):
    key = Talent.REJUVENATING_STEPS

    def on_step(self, hero, pts, game, floor_id):
        heal = pts * REJUVENATING_STEPS_HEAL_PER_LEVEL
        hero.hp = min(hero.get_total_max_hp(), hero.hp + heal)
        if hasattr(game, "add_event"):
            game.add_event(
                "HEAL",
                {"target": hero.id, "amount": heal, "x": hero.pos.x, "y": hero.pos.y},
                floor_id=floor_id,
            )


@register
class Farsight(TalentType):
    key = Talent.FARSIGHT

    def view_distance(self, hero, pts, value):
        return value + FARSIGHT_VIEW_BONUS_PER_LEVEL * pts
