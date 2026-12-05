"""Duelist talents (SPD `Talent` entries and their call sites)."""

import uuid

from app.engine.entities.buffs import add_buff, has_buff
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register, register_for
from app.engine.game.eating_time import MealTalent


@register
class StrengtheningMeal(TalentType):
    key = Talent.STRENGTHENING_MEAL
    hook_priority = {"on_food_eaten": 9}

    def on_food_eaten(self, hero, pts, game, food_item):
        from app.engine.game.physical_empower import set_physical_empower
        set_physical_empower(hero, 3, 1 + pts)


@register
class FocusedMeal(MealTalent):
    """Non-Duelists: bonus damage on the next hit (lvl/3 | lvl/2)."""

    key = Talent.FOCUSED_MEAL
    hook_priority = {"on_food_eaten": 10}

    def on_food_eaten(self, hero, pts, game, food_item):
        from app.engine.game.physical_empower import set_physical_empower
        set_physical_empower(hero, round(hero.level / (4.0 - pts)), 1)


@register_for("duelist")
class DuelistFocusedMeal(MealTalent):
    """Duelist: +0.67 | +1.0 weapon charge."""

    key = Talent.FOCUSED_MEAL
    hook_priority = {"on_food_eaten": 10}

    def on_food_eaten(self, hero, pts, game, food_item):
        charge_amt = 0.67 if pts == 1 else 1.0
        hero.gain_weapon_charge(charge_amt)
        if hasattr(game, "add_event"):
            game.add_event(
                "WEAPON_CHARGE",
                {"player": hero.id, "charge": hero.weapon_charge},
                floor_id=hero.floor_id,
                source_player_id=hero.id,
            )


@register
class LiquidAgility(TalentType):
    key = Talent.LIQUID_AGILITY
    hook_priority = {"on_potion_used": 1}

    def on_potion_used(self, hero, pts, game, potion_item, cell, factor):
        add_buff(hero.buffs, "liquid_agility_evasion", duration=5.0, level=pts)
        add_buff(hero.buffs, "liquid_agility_accuracy", duration=5.0, level=pts)


@register
class LethalHaste(TalentType):
    """Mob.die (non-Duelist, e.g. metamorphed): Greater Haste with a
    100-turn LethalHasteCooldown."""

    key = Talent.LETHAL_HASTE
    hook_priority = {"on_kill": 2}

    def on_kill(self, hero, pts, game, target, floor_id):
        from app.engine.game.greater_haste import apply_greater_haste
        if has_buff(hero.buffs, "lethal_haste_cooldown"):
            return
        add_buff(hero.buffs, "lethal_haste_cooldown", duration=100.0, level=1)
        apply_greater_haste(hero, 2 + 2 * pts)


@register_for("duelist")
class DuelistLethalHaste(TalentType):
    key = Talent.LETHAL_HASTE


@register
class AdventurersIntuition(TalentType):
    key = Talent.ADVENTURERS_INTUITION

    def weapon_id_speed(self, hero, pts, mult):
        return mult * (1.0 + 1.5 * pts)

    def armor_id_speed(self, hero, pts, mult):
        return mult * (1.0 + 0.75 * pts)

    def on_upgraded(self, hero, pts, game):
        """At rank 2, auto-identify currently equipped primary and secondary weapons."""
        if pts != 2:
            return
        belongings = getattr(hero, "belongings", None)
        if belongings is not None:
            weapon = getattr(belongings, "weapon", None)
            if weapon is not None and not getattr(weapon, "level_known", False):
                weapon.level_known = True
                weapon.cursed_known = True
            sec_weapon = getattr(belongings, "secondary_weapon", None)
            if sec_weapon is not None and not getattr(sec_weapon, "level_known", False):
                sec_weapon.level_known = True
                sec_weapon.cursed_known = True


@register
class UnencumberedSpirit(TalentType):
    key = Talent.UNENCUMBERED_SPIRIT

    def on_upgraded(self, hero, pts, game):
        """At rank 3, gift identified Cloth Armor and Gloves to player backpack/floor."""
        if pts != 3:
            return
        from app.engine.entities.items.actions import _floor_drop
        from app.engine.entities.items.equip import ClothArmor, make_named_melee_weapon

        cloth = ClothArmor(id=str(uuid.uuid4()), level_known=True, cursed_known=True)
        gloves = make_named_melee_weapon("Gloves", id=str(uuid.uuid4()), level_known=True, cursed_known=True)

        for item in (cloth, gloves):
            collected = False
            if hasattr(hero, "belongings") and hasattr(hero.belongings, "backpack"):
                collected = hero.belongings.backpack.collect(item)
            if not collected and hasattr(hero, "pos"):
                _floor_drop(game, hero, item, hero.pos.x, hero.pos.y)


@register
class SwiftEquip(TalentType):
    key = Talent.SWIFT_EQUIP

    def on_upgraded(self, hero, pts, game):
        """Initialize or top up Swift Equip charges when upgraded out of cooldown."""
        if getattr(hero, "swift_equip_cooldown", 0.0) <= 0.0:
            hero.swift_equip_charges = pts
