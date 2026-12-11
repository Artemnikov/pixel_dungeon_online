# Copyright (C) 2026 ArtemNikov
#
"""Trinity buffs (`actors/hero/spells/BodyForm.java`, `SpiritForm.java`, `abilities/cleric/Trinity.java`).

`TrinityForms` is the Trinity ability's own storage: the effect each of its three forms is imbued
with. An effect is the key of an item type (`item_types_discovered`): `enchant:<name>` or
`glyph:<name>` for the body form, a wand or thrown weapon kind for the mind form, a ring or
artifact kind for the spirit form.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional

from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import add_buff, get_buff
from app.engine.entities.degrade import reduce_level
from app.engine.entities.talent_enum import Talent
from app.engine.game.constants import (
    BODY_FORM_BASE_DURATION,
    BODY_FORM_DURATION_PER_POINT,
    MIND_FORM_BASE_LEVEL,
    PERMANENT_BUFF_DURATION,
    SPIRIT_FORM_ARTIFACT_BASE_LEVEL,
    SPIRIT_FORM_ARTIFACT_LEVEL_PER_POINT,
)
from app.engine.game.item_types_discovered import ENCHANT_PREFIX, GLYPH_PREFIX

TRINITY_FORMS = "trinity_forms"
BODY_FORM_BUFF = "body_form"
SPIRIT_FORM_BUFF = "spirit_form"
CHALICE_KIND = "chalice_of_blood"
STARVING_HUNGER = 450


def _pts(hero, talent: str) -> int:
    return hero.talents.points(talent)


def _java_round(value: float) -> int:
    return math.floor(value + 0.5)


def body_form_duration(hero) -> int:
    """`BodyForm.duration`."""
    return _java_round(BODY_FORM_BASE_DURATION + BODY_FORM_DURATION_PER_POINT * _pts(hero, Talent.BODY_FORM))


def mind_form_level(hero) -> int:
    """`MindForm.itemLevel` / `effectLevel`."""
    return MIND_FORM_BASE_LEVEL + _pts(hero, Talent.MIND_FORM)


def ring_level(hero) -> int:
    """`SpiritForm.ringLevel`."""
    return _pts(hero, Talent.SPIRIT_FORM)


def artifact_level(hero) -> int:
    """`SpiritForm.artifactLevel`."""
    return SPIRIT_FORM_ARTIFACT_BASE_LEVEL + SPIRIT_FORM_ARTIFACT_LEVEL_PER_POINT * _pts(hero, Talent.SPIRIT_FORM)


@dataclass(slots=True)
class TrinityFormsState:
    body: Optional[str] = None
    mind: Optional[str] = None
    spirit: Optional[str] = None


@register
class TrinityForms(BuffType):
    """The Trinity ability's `bodyForm` / `mindForm` / `spiritForm` fields."""

    key = TRINITY_FORMS
    State = TrinityFormsState


def trinity_forms(hero) -> TrinityFormsState:
    buff = get_buff(hero.buffs, TRINITY_FORMS)
    if buff is None:
        buff = add_buff(hero.buffs, TRINITY_FORMS, PERMANENT_BUFF_DURATION, 1, hero.id)
    return buff.state


@dataclass(slots=True)
class BodyFormState:
    effect: Optional[str] = None


@register
class BodyFormBuff(BuffType):
    """`BodyForm.BodyFormBuff`: an enchantment or glyph the hero has as if equipped."""

    key = BODY_FORM_BUFF
    State = BodyFormState


@dataclass(slots=True)
class SpiritFormState:
    effect: Optional[str] = None
    buff_class: Optional[str] = None
    heal_accum: float = 0.0


@register
class SpiritFormBuff(BuffType):
    """`SpiritForm.SpiritFormBuff`: a ring (or the Chalice) whose passive effect the hero has."""

    key = SPIRIT_FORM_BUFF
    State = SpiritFormState

    @staticmethod
    def _lends_might(buff) -> bool:
        return buff.state.buff_class == "might"

    def on_attach(self, entity, buff):
        if hasattr(entity, "belongings") and self._lends_might(buff):
            entity.update_ht()

    def on_detach(self, entity, buff):
        if hasattr(entity, "belongings") and self._lends_might(buff):
            entity.update_ht()

    def player_turn(self, game, player, buff):
        """`Regeneration.act` with a spirit-form Chalice of Blood (the equipped one takes precedence)."""
        state = buff.state
        if state.effect != CHALICE_KIND or player.has_buff("magic_immune"):
            return
        worn = player.belongings.artifact
        if worn is not None and worn.kind == CHALICE_KIND:
            return
        max_hp = player.get_total_max_hp()
        if player.hp >= max_hp or player.hunger >= STARVING_HUNGER:
            return
        from app.engine.entities.items.artifacts import _chalice_heal_rate
        state.heal_accum += _chalice_heal_rate(artifact_level(player))
        healed = min(int(state.heal_accum), max_hp - player.hp)
        if healed <= 0:
            return
        state.heal_accum -= healed
        player.hp += healed
        game.add_event("HEAL", {"target": player.id, "amount": healed, "x": player.pos.x, "y": player.pos.y},
                       floor_id=player.floor_id)


def spirit_form_ring_bonus(player, buff_class: str, buffed: bool) -> int:
    """`Ring.getBonus` / `getBuffedBonus` fallback: the borrowed ring's `soloBonus` when no worn ring gives it."""
    buff = get_buff(player.buffs, SPIRIT_FORM_BUFF)
    if buff is None or buff.state.buff_class != buff_class:
        return 0
    level = ring_level(player)
    if buffed:
        if player.has_buff("degrade"):
            level = reduce_level(level)
        if player.has_buff("enhanced_rings"):
            level += 1
    return level + 1


def body_form_effect(hero, prefix: str) -> Optional[str]:
    buff = get_buff(hero.buffs, BODY_FORM_BUFF) if hero is not None else None
    effect = buff.state.effect if buff is not None else None
    if effect is not None and effect.startswith(prefix):
        return effect[len(prefix):]
    return None


def body_form_enchant(hero) -> Optional[str]:
    return body_form_effect(hero, ENCHANT_PREFIX)


def body_form_glyph(hero) -> Optional[str]:
    return body_form_effect(hero, GLYPH_PREFIX)


def _hero_of(attacker: Any, game: Any):
    """The hero whose Body Form an attacker uses: the hero, or the owner of a mirror image / shadow clone."""
    if hasattr(attacker, "belongings"):
        return attacker
    owner_id = getattr(attacker, "owner_id", None)
    if owner_id is not None and game is not None:
        return game.players.get(owner_id)
    return None


def body_form_melee_proc(weapon, attacker, defender, damage: int, ctx) -> int:
    """`Weapon.proc` trinityEnchant (and `Hero.attackProc` / `MirrorImage.attackProc` unarmed): the
    Body Form enchantment procs after the weapon's own, unless the weapon already carries it."""
    hero = _hero_of(attacker, ctx.game)
    name = body_form_enchant(hero)
    if name is None or attacker.has_buff("magic_immune") or not defender.is_alive:
        return damage
    if defender.faction == attacker.faction:
        return damage
    from app.engine.entities.items.equip import MeleeWeapon, WornShortsword
    from app.engine.entities.weapons.weapon_enchants import apply_enchant_proc
    if weapon is None:
        weapon = WornShortsword()
    elif not isinstance(weapon, MeleeWeapon) or weapon.enchantment == name:
        return damage
    return apply_enchant_proc(name, attacker, defender, weapon, damage, ctx)


def body_form_armor_proc(defender, attacker, damage: int, floor_mobs, tile_x, tile_y, floor, add_event, game) -> int:
    """`Armor.proc` trinityGlyph (and `Hero.defenseProc` armorless): the Body Form glyph procs after the armor's own."""
    name = body_form_glyph(defender)
    if name is None or defender.has_buff("magic_immune"):
        return damage
    from app.engine.entities.armors.armor_glyphs import apply_glyph_proc
    from app.engine.entities.items.equip import ClothArmor
    armor = defender.belongings.armor
    if armor is None:
        armor = ClothArmor()
    elif armor.enchantment.type == name:
        return damage
    return apply_glyph_proc(name, defender, attacker, armor, damage, floor_mobs, tile_x, tile_y, floor,
                            add_event=add_event, game=game)


def body_form_glyph_armor(hero):
    """`Hero.glyphLevel` with Body Form: an armor carrying the lent glyph at the worn armor's level
    (0 when armorless), for the passive glyph effects; None when the worn armor has it already."""
    name = body_form_glyph(hero)
    if name is None:
        return None
    from app.engine.entities.items.equip import ArmorEnchantment, ClothArmor
    armor = hero.belongings.armor
    if armor is not None and armor.enchantment.type == name:
        return None
    lent = ClothArmor(enchantment=ArmorEnchantment(type=name))
    lent.level = armor.buffed_lvl() if armor is not None else 0
    return lent
