# Copyright (C) 2026 ArtemNikov
#
"""Tier 2 Holy Tome spells (actors/hero/spells/RecallInscription, Sunray, DivineSense, BlessSpell)."""
from __future__ import annotations

import uuid
from typing import Any

from app.engine.alchemy.recipes import SCROLL_TO_EXOTIC
from app.engine.entities.buffs import add_buff, remove_buff
from app.engine.entities.items.scrolls import Scroll, ScrollOfEnchantment, ScrollOfMetamorphosis, ScrollOfTransmutation
from app.engine.entities.runestones import InventoryStone, Runestone, StoneOfAugmentation, StoneOfEnchantment
from app.engine.entities.talent_enum import Talent
from app.engine.game.buff_types.cleric import USED_ITEM_TRACKER
from app.engine.game.charm import set_barrier
from app.engine.game.cleric_spell_base import ClericSpell, life_linked_ally, register_spell
from app.engine.game.cleric_spell_util import (
    bolt,
    char_at,
    hero_damage,
    hurt,
    is_ally,
    max_hp_of,
    refuse,
    sees,
)
from app.engine.game.cleric_spells_t1 import SELF_TARGET
from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
from app.engine.game.constants import (
    DIVINE_SENSE_DURATION,
    PERMANENT_BUFF_DURATION,
    SUNRAY_DAMAGE,
)

DIVINE_SENSE_TRACKER = "divine_sense"
SUNRAY_USED_TRACKER = "sunray_used_tracker"
SUNRAY_RECENTLY_BLINDED_TRACKER = "sunray_recently_blinded_tracker"


_EXOTIC_SCROLLS = frozenset(SCROLL_TO_EXOTIC.values()) | {ScrollOfMetamorphosis, ScrollOfEnchantment}


def _pts(hero, talent: str) -> int:
    return hero.talents.points(talent)


@register_spell
class RecallInscription(ClericSpell):
    id = "recall_inscription"
    tier = 2
    cast_sound = "READ"
    cast_animation = "operate"
    cast_glow = "golden"

    @staticmethod
    def _tracker_item(hero):
        tracker = hero.get_buff(USED_ITEM_TRACKER)
        return None if tracker is None else tracker.state.item

    def charge_use(self, hero):
        item = self._tracker_item(hero)
        if item is None:
            return 0
        if issubclass(item, Scroll):
            if item in _EXOTIC_SCROLLS:
                return 8 if item in (ScrollOfMetamorphosis, ScrollOfEnchantment) else 4
            return 6 if item is ScrollOfTransmutation else 3
        if issubclass(item, Runestone):
            return 4 if item in (StoneOfAugmentation, StoneOfEnchantment) else 2
        return 0

    def can_cast(self, game, hero):
        return hero.has_buff(USED_ITEM_TRACKER)

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        item_cls = self._tracker_item(hero)
        if item_cls is None:
            return False
        item = item_cls(id=str(uuid.uuid4()))
        if issubclass(item_cls, InventoryStone):
            from app.engine.entities.runestone_actions import recall_inventory_stone
            recall_inventory_stone(game, hero, item)
        elif issubclass(item_cls, Scroll):
            from app.engine.entities.scroll_actions import action_read
            action_read(game, hero, item, tx, ty, recalled=True)
        else:
            from app.engine.entities.runestone_actions import action_throw_runestone
            action_throw_runestone(game, hero, item, tx, ty, recalled=True)
        game.add_event("RECALL_INSCRIPTION", {"player": hero.id}, floor_id=hero.floor_id)
        self.finish_cast(game, hero, tome)
        remove_buff(hero.buffs, USED_ITEM_TRACKER)
        return True


@register_spell
class Sunray(ClericSpell):
    id = "sunray"
    tier = 2
    targeting = "bolt"
    cast_sound = "RAY"
    cast_animation = "zap"

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        if tx is None or ty is None:
            return refuse(game, hero)
        floor = game._get_or_create_floor(hero.floor_id)
        aim = bolt(game, hero, floor, tx, ty)
        cx, cy = aim.collision_pos
        ch = char_at(game, hero, floor, cx, cy)
        if ch is hero:
            return refuse(game, hero, SELF_TARGET)
        pts = _pts(hero, Talent.SUNRAY)
        game.add_event(
            "RANGED_ATTACK",
            {"source": hero.id, "x": hero.pos.x, "y": hero.pos.y, "target_x": cx, "target_y": cy,
             "projectile": None, "crit": False, "grim_proc": False, "beam_type": "sun_ray", "sound": "RAY",
             "is_wand": True, "is_bow": False, "next_attack_in_ms": None},
            floor_id=hero.floor_id,
        )
        if ch is not None:
            lo, hi = SUNRAY_DAMAGE[2 if pts == 2 else 1]
            hurt(game, hero, floor, ch, hi if ch.is_unholy else hero_damage(lo, hi, hero), splash_count=5)
            if ch.is_alive:
                turns = 2.0 + 2.0 * pts
                if ch.has_buff("blindness") and ch.has_buff(SUNRAY_RECENTLY_BLINDED_TRACKER):
                    add_buff(ch.buffs, "paralysis", turns, level=1, stack_mode="extend")
                    remove_buff(ch.buffs, SUNRAY_RECENTLY_BLINDED_TRACKER)
                elif not ch.has_buff(SUNRAY_USED_TRACKER):
                    add_buff(ch.buffs, "blindness", turns, level=1, stack_mode="extend")
                    add_buff(ch.buffs, SUNRAY_RECENTLY_BLINDED_TRACKER, turns, stack_mode="extend")
                    add_buff(ch.buffs, SUNRAY_USED_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")
                get_cleric_subclass_strategy(hero).illuminate(ch)
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        return True


@register_spell
class DivineSense(ClericSpell):
    id = "divine_sense"
    tier = 2
    cast_sound = "READ"
    cast_animation = "operate"

    def charge_use(self, hero):
        return 2

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        add_buff(hero.buffs, DIVINE_SENSE_TRACKER, DIVINE_SENSE_DURATION, level=1, stack_mode="extend")
        game._invalidate_fov_cache()
        ally = life_linked_ally(game, hero)
        if ally is not None:
            add_buff(ally.buffs, DIVINE_SENSE_TRACKER, DIVINE_SENSE_DURATION, level=1, stack_mode="extend")
        game.spend_hero(hero, 0.0)
        self.finish_cast(game, hero, tome)
        return True


@register_spell
class Bless(ClericSpell):
    id = "bless"
    tier = 2
    targeting = "target"
    cast_sound = "TELEPORT"

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        floor = game._get_or_create_floor(hero.floor_id)
        ch = char_at(game, hero, floor, tx, ty)
        if ch is None or not sees(game, hero, tx, ty):
            return refuse(game, hero, "You must target a visible character.")
        self._affect(game, hero, floor, ch)
        game.spend_hero(hero, 1.0)
        ally = life_linked_ally(game, hero)
        if ally is not None:
            if ch is hero:
                self._affect(game, hero, floor, ally)
            elif ally is ch:
                self._affect(game, hero, floor, hero)
        self.finish_cast(game, hero, tome)
        return True

    def _affect(self, game: Any, hero, floor, ch) -> None:
        pts = _pts(hero, Talent.BLESS)
        game.add_event("FLARE", {"x": ch.pos.x, "y": ch.pos.y, "color": "#FFFF00", "radius": 32, "rays": 6},
                       floor_id=floor.floor_id)
        if ch is hero:
            add_buff(ch.buffs, "bless", 2.0 + 4 * pts, level=1, stack_mode="extend")
            set_barrier(ch, 5 + 5 * pts)
            game.add_event("SHIELD", {"player": hero.id, "amount": 5 + 5 * pts},
                           floor_id=floor.floor_id, source_player_id=hero.id)
        else:
            add_buff(ch.buffs, "bless", 5.0 + 5 * pts, level=1, stack_mode="extend")
            total_heal = 5 + 5 * pts
            missing = max_hp_of(ch) - ch.hp
            if missing < total_heal:
                barrier = max(total_heal - missing, 0)
                if ch.hp != max_hp_of(ch):
                    ch.hp = max_hp_of(ch)
                    game.add_event("HEAL", {"target": ch.id, "amount": total_heal - barrier}, floor_id=floor.floor_id)
                if barrier > 0:
                    set_barrier(ch, barrier)
            else:
                ch.hp += total_heal
                game.add_event("HEAL", {"target": ch.id, "amount": total_heal}, floor_id=floor.floor_id)
        if not is_ally(hero, ch):
            get_cleric_subclass_strategy(hero).illuminate(ch)
