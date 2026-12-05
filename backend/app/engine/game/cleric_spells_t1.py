# Copyright (C) 2026 ArtemNikov
#
"""Tier 1 Holy Tome spells (actors/hero/spells/GuidingLight, HolyWeapon, HolyWard, HolyIntuition, ShieldOfLight)."""
from __future__ import annotations

from typing import Any

from app.engine.entities.buffs import add_buff
from app.engine.entities.items.equip import EquipableItem
from app.engine.entities.talent_enum import Talent
from app.engine.entities.wands.base import Wand
from app.engine.game.buff_types.cleric import GUIDING_LIGHT_PRIEST_COOLDOWN
from app.engine.game.cleric_spell_base import ClericSpell, life_linked_ally, register_spell
from app.engine.game.cleric_spell_util import bolt, char_at, hero_damage, hurt, is_ally, refuse, sees
from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
from app.engine.game.constants import (
    GUIDING_LIGHT_DAMAGE,
    GUIDING_LIGHT_PRIEST_COOLDOWN as PRIEST_COOLDOWN_TURNS,
    HOLY_WEAPON_DURATION,
    PERMANENT_BUFF_DURATION,
    SHIELD_OF_LIGHT_ALLY_TURNS,
    SHIELD_OF_LIGHT_CAST_TURNS,
)
from app.engine.game.terrain_effects import press_cell

ILLUMINATED = "illuminated"
WAS_ILLUMINATED_TRACKER = "was_illuminated_tracker"
HOLY_WEAPON = "holy_weapon"
HOLY_WARD = "holy_ward"
SHIELD_OF_LIGHT_TRACKER = "shield_of_light_tracker"
SELF_TARGET = "You can't target yourself."


def _pts(hero, talent: str) -> int:
    return hero.talents.points(talent)


def illuminate(ch: Any) -> None:
    """`Buff.affect(ch, GuidingLight.Illuminated.class)`."""
    add_buff(ch.buffs, ILLUMINATED, PERMANENT_BUFF_DURATION, stack_mode="extend")


@register_spell
class GuidingLight(ClericSpell):
    id = "guiding_light"
    tier = 1
    targeting = "bolt"
    cast_sound = "ZAP"

    def charge_use(self, hero):
        if get_cleric_subclass_strategy(hero).priest and not hero.has_buff(GUIDING_LIGHT_PRIEST_COOLDOWN):
            return 0
        return 1

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        if tx is None or ty is None:
            return refuse(game, hero)
        floor = game._get_or_create_floor(hero.floor_id)
        aim = bolt(game, hero, floor, tx, ty)
        cx, cy = aim.collision_pos
        ch = char_at(game, hero, floor, cx, cy)
        if ch is hero:
            return refuse(game, hero, SELF_TARGET)
        game.add_event(
            "RANGED_ATTACK",
            {"source": hero.id, "x": hero.pos.x, "y": hero.pos.y, "target_x": cx, "target_y": cy,
             "projectile": "light_missile", "crit": False, "grim_proc": False, "beam_type": None,
             "sound": "ATTACK_MAGIC", "is_wand": True, "is_bow": False, "next_attack_in_ms": None},
            floor_id=hero.floor_id,
        )
        if ch is not None:
            hurt(game, hero, floor, ch, hero_damage(*GUIDING_LIGHT_DAMAGE, hero),
                 projectile="light_missile", splash_count=3)
            if ch.is_alive:
                illuminate(ch)
                add_buff(ch.buffs, WAS_ILLUMINATED_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")
        else:
            press_cell(floor, (cx, cy), trampler=hero, game=game)
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        if get_cleric_subclass_strategy(hero).priest and not hero.has_buff(GUIDING_LIGHT_PRIEST_COOLDOWN):
            add_buff(hero.buffs, GUIDING_LIGHT_PRIEST_COOLDOWN, PRIEST_COOLDOWN_TURNS, stack_mode="extend")
        return True


class _HolyAura(ClericSpell):
    buff_key = ""
    cast_sound = "READ"
    cast_animation = "operate"
    cast_glow = "golden"

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        add_buff(hero.buffs, self.buff_key, HOLY_WEAPON_DURATION, stack_mode="stack")
        game.spend_hero(hero, 0.0)
        self.finish_cast(game, hero, tome)
        return True


@register_spell
class HolyWeapon(_HolyAura):
    id = "holy_weapon"
    buff_key = HOLY_WEAPON

    def charge_use(self, hero):
        return 2


@register_spell
class HolyWard(_HolyAura):
    id = "holy_ward"
    buff_key = HOLY_WARD


@register_spell
class HolyIntuition(ClericSpell):
    id = "holy_intuition"
    tier = 1
    targeting = "item"
    cast_sound = "READ"
    cast_animation = "read"

    def charge_use(self, hero):
        return 4 - _pts(hero, Talent.HOLY_INTUITION)

    @staticmethod
    def usable_on(item) -> bool:
        return isinstance(item, (EquipableItem, Wand)) and not item.is_identified() and not item.cursed_known

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        item = hero.belongings.get_item(item_id) if item_id else None
        if item is None or not self.usable_on(item):
            return refuse(game, hero)
        item.cursed_known = True
        game.add_event("MESSAGE", {"text": "You sense malevolent magic lurking within this item." if item.cursed
                                   else "This item is free of malevolent magic.",
                                   "color": "warning" if item.cursed else "info"}, player_id=hero.id)
        game.add_event("HOLY_INTUITION", {"player": hero.id, "item": item.id, "cursed": bool(item.cursed)},
                       floor_id=hero.floor_id)
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        return True


@register_spell
class ShieldOfLight(ClericSpell):
    id = "shield_of_light"
    tier = 1
    targeting = "target"
    cast_sound = "READ"
    cast_animation = "operate"

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        floor = game._get_or_create_floor(hero.floor_id)
        ch = char_at(game, hero, floor, tx, ty)
        if ch is None or is_ally(hero, ch) or not sees(game, hero, tx, ty):
            return refuse(game, hero, "You must target a visible enemy.")
        tracker = add_buff(hero.buffs, SHIELD_OF_LIGHT_TRACKER, SHIELD_OF_LIGHT_CAST_TURNS, level=_pts(hero, Talent.SHIELD_OF_LIGHT), stack_mode="extend")
        tracker.source_id = ch.id
        get_cleric_subclass_strategy(hero).illuminate(ch)
        ally = life_linked_ally(game, hero)
        if ally is not None:
            ally_tracker = add_buff(ally.buffs, SHIELD_OF_LIGHT_TRACKER, SHIELD_OF_LIGHT_ALLY_TURNS,
                                  level=_pts(hero, Talent.SHIELD_OF_LIGHT), stack_mode="extend")
            ally_tracker.source_id = ch.id
        game.spend_hero(hero, 0.0)
        self.finish_cast(game, hero, tome)
        return True
