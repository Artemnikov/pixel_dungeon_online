"""Warrior talents (SPD `Talent` entries and their call sites)."""

import math
import random

from app.engine.entities.buffs import add_buff, remove_buff
from app.engine.entities.items.broken_seal import COMMON_GLYPHS, UNCOMMON_GLYPHS
from app.engine.entities.items.equip import Armor, MissileWeapon
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register, register_for
from app.engine.game.buff_types.warrior import affect_warrior_shield, java_round
from app.engine.game.charm import set_barrier
from app.engine.game.constants import (
    HEARTY_MEAL_BASE_HEAL,
    HEARTY_MEAL_HEAL_PER_LEVEL,
    HEARTY_MEAL_THRESHOLD,
    HEROIC_ENERGY_CHARGE_MULT,
    IMPROVISED_PROJECTILES_COOLDOWN,
    LETHAL_MOMENTUM_BASE_CHANCE,
    LETHAL_MOMENTUM_CHANCE_PER_POINT,
    LIQUID_WILLPOWER_BASE_RATIO,
    LIQUID_WILLPOWER_RATIO_PER_LEVEL,
    MEAL_TALENT_EATING_TIME_REDUCTION,
    PERMANENT_BUFF_DURATION,
    PROVOKED_ANGER_DURATION,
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
class VeteransIntuition(TalentType):
    """Armor (and melee weapons) identify faster; two points identify worn armor."""

    key = Talent.VETERANS_INTUITION

    def weapon_id_speed(self, hero, pts, mult):
        return mult * (1.0 + 0.75 * pts)

    def armor_id_speed(self, hero, pts, mult):
        return mult * (1.0 + pts)

    def on_item_equipped(self, hero, pts, item):
        if pts == 2 and isinstance(item, Armor):
            item.level_known = True
            item.cursed_known = True

    def on_upgraded(self, hero, pts, game):
        armor = hero.belongings.armor
        if pts == 2 and armor is not None:
            armor.level_known = True
            armor.cursed_known = True


@register
class ProvokedAnger(TalentType):
    key = Talent.PROVOKED_ANGER

    def on_shield_broken(self, hero, pts):
        add_buff(hero.buffs, "provoked_anger_tracker", duration=PROVOKED_ANGER_DURATION, level=1)

    def on_attack_proc(self, hero, pts, dmg, enemy, surprise=False):
        if remove_buff(hero.buffs, "provoked_anger_tracker") is not None:
            return dmg + 1 + 2 * pts
        return dmg


@register_for("warrior")
class IronWill(TalentType):
    """The seal's shield grows by a point per rank."""

    key = Talent.IRON_WILL

    def seal_max_shield(self, hero, pts, value):
        return value + pts if value > 0 else value


@register
class MetamorphedIronWill(TalentType):
    """Metamorphosis: no seal needed, the shield is the talent's rank."""

    key = Talent.IRON_WILL

    def seal_max_shield(self, hero, pts, value):
        return pts

    def on_upgraded(self, hero, pts, game):
        affect_warrior_shield(hero)


class RunicTransference(TalentType):
    """The seal carries glyphs: common and uncommon ones at one point, any at two."""

    key = Talent.RUNIC_TRANSFERENCE

    def seal_glyph_transfer(self, hero, pts, value, glyph):
        return pts == 2 or (pts == 1 and glyph in COMMON_GLYPHS + UNCOMMON_GLYPHS)


@register_for("warrior")
class WarriorRunicTransference(RunicTransference):
    pass


@register
class MetamorphedRunicTransference(RunicTransference):
    """Metamorphosis: armor keeps its glyph through the first upgrades."""

    def armor_glyph_loss_start(self, hero, pts, value):
        return value + 1 + pts


@register
class IronStomach(TalentType):
    key = Talent.IRON_STOMACH
    hook_priority = {"on_food_eaten": 1}

    def eating_time(self, hero, pts, value, food_item):
        return max(0.0, value - MEAL_TALENT_EATING_TIME_REDUCTION)

    def on_food_eaten(self, hero, pts, game, food_item):
        eating = game.eating_time(hero, food_item)
        if eating > 0:
            add_buff(hero.buffs, "warrior_food_immunity", duration=eating, level=1)


@register
class LiquidWillpower(TalentType):
    key = Talent.LIQUID_WILLPOWER
    hook_priority = {"on_potion_used": 0}

    def on_potion_used(self, hero, pts, game, potion_item):
        shield = java_round(
            hero.get_total_max_hp() * (LIQUID_WILLPOWER_BASE_RATIO + LIQUID_WILLPOWER_RATIO_PER_LEVEL * pts)
        )
        if shield > 0:
            set_barrier(hero, shield)


@register
class LethalMomentum(TalentType):
    """A kill may make the attack that landed it free."""

    key = Talent.LETHAL_MOMENTUM
    hook_priority = {"on_kill": 1}

    def on_kill(self, hero, pts, game, target, floor_id):
        if random.random() < LETHAL_MOMENTUM_BASE_CHANCE + LETHAL_MOMENTUM_CHANCE_PER_POINT * pts:
            add_buff(hero.buffs, "lethal_momentum_tracker", duration=1.0, level=1)


@register
class ImprovisedProjectiles(TalentType):
    key = Talent.IMPROVISED_PROJECTILES

    def on_item_thrown(self, hero, pts, game, item, target):
        if isinstance(item, MissileWeapon) or hero.has_buff("improvised_projectile_cooldown"):
            return
        if target is None or target.faction == hero.faction:
            return
        game.add_event("PLAY_SOUND", {"sound": "HIT"}, floor_id=hero.floor_id)
        add_buff(target.buffs, "blindness", duration=1.0 + pts, level=1)
        add_buff(hero.buffs, "improvised_projectile_cooldown",
                 duration=IMPROVISED_PROJECTILES_COOLDOWN, level=1)


@register
class HoldFast(TalentType):
    """Resting plants the hero: armor, and slower decay of shields and combos."""

    key = Talent.HOLD_FAST

    def on_rest(self, hero, pts, game):
        buff = hero.buffs.get("hold_fast") or add_buff(hero.buffs, "hold_fast", PERMANENT_BUFF_DURATION)
        buff.state.pos = (hero.pos.x, hero.pos.y)


@register
class Strongman(TalentType):
    """SPD Hero.STR: + floor(STR * (0.03 + 0.05 * points))."""

    key = Talent.STRONGMAN

    def strength(self, hero, pts, bonus, base):
        return bonus + math.floor(base * (STRONGMAN_BASE_BONUS + STRONGMAN_BONUS_PER_POINT * pts))


@register
class HeroicEnergy(TalentType):
    """Every class's armor abilities cost less charge."""

    key = Talent.HEROIC_ENERGY

    def charge_use(self, hero, pts, value):
        return value * HEROIC_ENERGY_CHARGE_MULT[min(pts, 4)]
