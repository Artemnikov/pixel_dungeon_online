"""Mage talents (SPD `Talent` entries and their call sites)."""

from app.engine.entities.buffs import add_buff
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register
from app.engine.game.constants import (
    EMPOWERING_MEAL_CHARGES,
    ENERGIZING_MEAL_BASE_DURATION,
    ENERGIZING_MEAL_DURATION_PER_LEVEL,
    SOUL_EATER_BASE_HEAL,
    SOUL_EATER_HEAL_PER_LEVEL,
)


@register
class EmpoweringMeal(TalentType):
    key = Talent.EMPOWERING_MEAL
    hook_priority = {"on_food_eaten": 3}

    def on_food_eaten(self, hero, pts, game, food_item):
        add_buff(hero.buffs, "wand_empower", duration=999999.0, level=EMPOWERING_MEAL_CHARGES, stack_mode="extend")
        if hasattr(game, "add_event"):
            game.add_event("ENERGY_BURST", {"player": hero.id}, floor_id=hero.floor_id)


@register
class EnergizingMeal(TalentType):
    key = Talent.ENERGIZING_MEAL
    hook_priority = {"on_food_eaten": 5}

    def on_food_eaten(self, hero, pts, game, food_item):
        duration = ENERGIZING_MEAL_BASE_DURATION + ENERGIZING_MEAL_DURATION_PER_LEVEL * pts
        add_buff(hero.buffs, "recharging", duration=duration)


@register
class SoulEater(TalentType):
    key = Talent.SOUL_EATER
    hook_priority = {"on_kill": 3}

    def on_kill(self, hero, pts, game, target, floor_id):
        healing = SOUL_EATER_BASE_HEAL + SOUL_EATER_HEAL_PER_LEVEL * pts
        hero.hp = min(hero.get_total_max_hp(), hero.hp + healing)
        if hasattr(game, "add_event"):
            game.add_event(
                "HEAL",
                {"target": hero.id, "amount": healing, "x": hero.pos.x, "y": hero.pos.y},
                floor_id=floor_id,
            )
