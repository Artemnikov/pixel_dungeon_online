"""Warrior talents (SPD `Talent` entries and their call sites)."""

import math
import random

from app.engine.entities.buffs import add_buff
from app.engine.entities.subclasses import Subclass
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register
from app.engine.game.constants import (
    HEARTY_MEAL_BASE_HEAL,
    HEARTY_MEAL_HEAL_PER_LEVEL,
    HEARTY_MEAL_THRESHOLD,
    IRON_STOMACH_IMMUNITY_DURATION_PER_LEVEL,
    LIQUID_WILLPOWER_BASE_RATIO,
    LIQUID_WILLPOWER_RATIO_PER_LEVEL,
    LIQUID_WILLPOWER_SHIELD_DECAY,
    STRONGMAN_BASE_BONUS,
    STRONGMAN_BONUS_PER_POINT,
)


@register
class HeartyMeal(TalentType):
    key = Talent.HEARTY_MEAL
    hook_priority = {"on_food_eaten": 0}

    def on_food_eaten(self, hero, pts, game, food_item):
        if hero.hp / max(hero.get_total_max_hp(), 1) < HEARTY_MEAL_THRESHOLD:
            healing = HEARTY_MEAL_BASE_HEAL + HEARTY_MEAL_HEAL_PER_LEVEL * pts
            hero.hp = min(hero.get_total_max_hp(), hero.hp + healing)


@register
class IronStomach(TalentType):
    key = Talent.IRON_STOMACH
    hook_priority = {"on_food_eaten": 1}

    def on_food_eaten(self, hero, pts, game, food_item):
        add_buff(
            hero.buffs,
            "iron_stomach_immunity",
            duration=IRON_STOMACH_IMMUNITY_DURATION_PER_LEVEL * pts,
            level=1,
        )


@register
class LiquidWillpower(TalentType):
    key = Talent.LIQUID_WILLPOWER
    hook_priority = {"on_potion_used": 0}

    def on_potion_used(self, hero, pts, game, potion_item):
        shield_amt = round(
            hero.get_total_max_hp() * (LIQUID_WILLPOWER_BASE_RATIO + LIQUID_WILLPOWER_RATIO_PER_LEVEL * pts)
        )
        if shield_amt > 0:
            hero.add_shield("liquid_willpower", shield_amt, priority=1, decay=LIQUID_WILLPOWER_SHIELD_DECAY)


@register
class LethalMomentum(TalentType):
    key = Talent.LETHAL_MOMENTUM
    hook_priority = {"on_kill": 1}

    def on_kill(self, hero, pts, game, target, floor_id):
        if random.random() < 0.34 + 0.33 * pts:
            add_buff(hero.buffs, "lethal_momentum_tracker", duration=5.0, level=1)
            if hasattr(game, "add_event"):
                game.add_event(
                    "LETHAL_MOMENTUM",
                    {"player": hero.id},
                    floor_id=floor_id,
                    source_player_id=hero.id,
                )


@register
class Cleave(TalentType):
    key = Talent.CLEAVE
    hook_priority = {"on_kill": 0}

    def on_kill(self, hero, pts, game, target, floor_id):
        if hero.subclass_info.subclass == Subclass.GLADIATOR and hero.combo_count > 0:
            hero.combo_timer = 15.0 + 15.0 * pts
            hero.combo_initial_time = hero.combo_timer


@register
class Strongman(TalentType):
    """SPD Hero.STR: + floor(STR * (0.03 + 0.05 * points))."""

    key = Talent.STRONGMAN

    def strength(self, hero, pts, bonus, base):
        return bonus + math.floor(base * (STRONGMAN_BASE_BONUS + STRONGMAN_BONUS_PER_POINT * pts))
