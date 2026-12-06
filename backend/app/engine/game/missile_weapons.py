# Copyright (C) 2026 ArtemNikov
#
"""Thrown weapons wearing out and being identified by use (SPD
`MissileWeapon.durabilityPerUse`, `decrementDurability`, `proc`, `Weapon.proc`)."""

import math

from app.engine.entities.items.equip import MissileWeapon, SpiritBow
from app.engine.game.buff_types.weapon_abilities import CHARGED_SHOT, SWORD_DANCE, augment_delay
from app.engine.game.darts import dart_damage_range, tipped_durability_per_use
from app.engine.game.mage_ability_base import hero_damage_int_range
from app.engine.game.shard_of_oblivion import identify, identify_or_ready, passive_id_disabled, set_id_ready

from app.engine.entities.items.darts import Dart
from app.engine.entities.rings import furor_multiplier
from app.engine.game.constants import (
    ENCUMBRANCE_DELAY_FACTOR,
    SWORD_DANCE_SPEED_BONUS,
    MISSILE_DURABILITY_EPSILON,
    MISSILE_MAX_DURABILITY,
    MISSILE_UNBREAKABLE_USES,
    MISSILE_USES_LEVEL_FACTOR,
)


def _round(value: float) -> int:
    return math.floor(value + 0.5)


def aims_at_char(game, player, tx: int, ty: int, target_entity_id=None) -> bool:
    """`MissileWeapon.castDelay`: a throw is slowed by the weapon only when a character is at the cell."""
    if target_entity_id is not None:
        return True
    floor = game._get_or_create_floor(player.floor_id)
    return game._entity_at(floor, player.floor_id, tx, ty, player.id) is not None


def required_strength(item) -> int:
    return item.strength_requirement if isinstance(item, SpiritBow) else item.str_req()


def speed_multiplier(player, item) -> float:
    """`Weapon.speedMultiplier`: Ring of Furor plus Sword Dance's 0.6, and for the Spirit Bow Nature's Power."""
    speed = furor_multiplier(player)
    if player.has_buff(SWORD_DANCE):
        speed += SWORD_DANCE_SPEED_BONUS
    if isinstance(item, SpiritBow) and player.has_buff("natures_power"):
        from app.engine.game.huntress_armor_abilities import natures_power_bow_bonus
        speed += natures_power_bow_bonus(player)
    return speed


def delay_factor(player, item) -> float:
    """`Weapon.delayFactor`: the augmented delay, slowed 1.2x per point of
    strength the hero lacks and sped by the weapon's speed multiplier."""
    delay = augment_delay(item, item.attack_cooldown)
    encumbrance = required_strength(item) - player.get_effective_strength()
    if encumbrance > 0:
        delay *= ENCUMBRANCE_DELAY_FACTOR ** encumbrance
    return delay / speed_multiplier(player, item)


def cast_delay(game, player, item, base: float, tx: int, ty: int, target_entity_id=None) -> float:
    """`MissileWeapon.castDelay`: a shot at a character takes the weapon's delay factor, any other throw `base`."""
    if isinstance(item, (SpiritBow, MissileWeapon)) and aims_at_char(game, player, tx, ty, target_entity_id):
        return delay_factor(player, item)
    return base


def item_damage_range(attacker, item) -> tuple:
    """`Weapon.min()` / `max()` of a thrown weapon or the Spirit Bow."""
    if isinstance(item, SpiritBow):
        return item.dmg_min(attacker.level), item.dmg_max(attacker.level)
    if isinstance(item, Dart):
        return dart_damage_range(attacker, item)
    lvl = item.buffed_lvl()
    return item.dmg_min(lvl), item.dmg_max(lvl)


def excess_strength_damage(attacker, item) -> int:
    """`MissileWeapon.damageRoll`: strength beyond the weapon's requirement adds damage."""
    if not hasattr(attacker, "get_effective_strength"):
        return 0
    excess = attacker.get_effective_strength() - required_strength(item)
    return hero_damage_int_range(attacker, 0, excess) if excess > 0 else 0


def durability_per_use(item, hero, game=None, target_cell=None) -> float:
    """`MissileWeapon.durabilityPerUse()`: 0 for a set that lasts forever."""
    from app.engine.entities.rings import ring_bonus

    if item.tipped:
        return tipped_durability_per_use(item, hero, game, target_cell)
    usages = item.base_uses() * MISSILE_USES_LEVEL_FACTOR ** item.level
    usages = hero.talents.fold("missile_uses", usages)
    usages /= augment_delay(item, 1.0)
    usages *= 1.2 ** ring_bonus(hero, "aim")
    if usages >= MISSILE_UNBREAKABLE_USES:
        return 0.0
    return MISSILE_MAX_DURABILITY / _round(usages) + MISSILE_DURABILITY_EPSILON


def _wear_text(item, broken: bool) -> str:
    if item.tipped:
        return "Your dart's tip has expired." if broken else "Your dart's tip is about to expire."
    return "One of your thrown weapons has broken." if broken else "Your thrown weapon is about to break."


def wear_on_hit(game, hero, item, target_cell=None) -> bool:
    """`MissileWeapon.decrementDurability`: a hit wears the stack the weapon was
    thrown from (or the weapon itself); returns whether the weapon survived."""
    if isinstance(item, Dart):
        hero.remove_buff(CHARGED_SHOT)
    parent = item._parent
    if parent is not None:
        per_use = durability_per_use(parent, hero, game, target_cell)
        if parent.durability <= per_use:
            item.durability = 0.0
            parent.durability = MISSILE_MAX_DURABILITY
            if per_use < MISSILE_MAX_DURABILITY:
                _message(game, hero, _wear_text(item, True), "negative")
        else:
            parent.durability -= per_use
            if 0 < parent.durability <= per_use:
                _message(game, hero, _wear_text(item, False), "warning")
        item._parent = None
    else:
        per_use = durability_per_use(item, hero, game, target_cell)
        item.durability -= per_use
        if 0 < item.durability <= per_use:
            _message(game, hero, _wear_text(item, False), "warning")
        elif per_use < MISSILE_MAX_DURABILITY and item.durability <= 0:
            _message(game, hero, _wear_text(item, True), "negative")
    return item.durability > 0


def identify_by_use(game, hero, item) -> None:
    """`MissileWeapon.proc` / `Weapon.proc`: a hit counts toward identifying the
    thrown weapon, and its stack (`parent`)."""
    parent = item._parent
    item.cursed_known = True
    if parent is not None:
        parent.cursed_known = True
    if hero.talents.fold("missile_instant_id", False):
        item.uses_left_to_id = min(item.uses_left_to_id, 0.0)
        item.available_uses_to_id = max(item.uses_left_to_id, 0.0)
    last_shot = (parent is None and item.durability <= durability_per_use(item, hero))
    if not last_shot and not item.level_known:
        uses = min(item.available_uses_to_id, hero.talents.fold("missile_id_speed", 1.0))
        item.available_uses_to_id -= uses
        item.uses_left_to_id -= uses
        if item.uses_left_to_id <= 0:
            if identify_or_ready(hero, item, lambda text: _message(game, hero, text, "positive")):
                _message(game, hero, "You are now familiar enough with your thrown weapon to identify it.", "positive")
    if parent is not None and parent.uses_left_to_id > item.uses_left_to_id:
        diff = parent.uses_left_to_id - item.uses_left_to_id
        parent.uses_left_to_id -= diff
        parent.available_uses_to_id -= diff
        if item.uses_left_to_id <= 0:
            if passive_id_disabled(hero):
                set_id_ready(parent)
            else:
                identify(parent)
    elif parent is not None and item.level_known and item.cursed_known and not parent.level_known:
        identify(parent)


def _message(game, hero, text: str, color: str) -> None:
    game.add_event("MESSAGE", {"text": text, "color": color}, player_id=hero.id)
