# Copyright (C) 2026 ArtemNikov
#
"""The Rogue's Shadow Clone (actors/hero/abilities/rogue/ShadowClone.java):
summoning it, its per-attack damage, armor and procs, and directing it
(`DirectableAlly.directTocell`)."""
from __future__ import annotations

import random
import uuid
from typing import Any, Optional

from app.engine.entities.base import Position, is_hostile, normal_int_range
from app.engine.entities.mobs import ShadowClone
from app.engine.entities.player import Player
from app.engine.entities.talent_enum import Talent
from app.engine.game.boss_targets import player_fov
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.constants import (
    CLONED_ARMOR_RATIO,
    PERFECT_COPY_RATIO,
    SHADOW_BLADE_RATIO,
    SHADOW_CLONE_DAMAGE,
    SHADOW_CLONE_HP,
    SHADOW_CLONE_PROC_SIDES,
)
from app.engine.game.rogue_armor_abilities import _pts


CLONE_DIRECT_TEXTS = (
    "Your clone moves to that position.",
    "Your clone moves to follow you.",
    "Your clone moves to attack!",
)


def living_clone(floor, owner: Player) -> Optional[ShadowClone]:
    return next(
        (m for m in floor.mobs.values()
         if isinstance(m, ShadowClone) and m.is_alive and m.owner_id == owner.id),
        None,
    )


def summon(owner: Player, x: int, y: int) -> ShadowClone:
    """`new ShadowAlly(hero.lvl)`: HP and defense are fixed at the summon."""
    hp = SHADOW_CLONE_HP
    hp_bonus = java_round(PERFECT_COPY_RATIO * _pts(owner, Talent.PERFECT_COPY) * (15 + 5 * owner.level))
    if hp_bonus > 0:
        hp += hp_bonus
    clone = ShadowClone(
        id=f"shadow_clone_{uuid.uuid4().hex[:8]}",
        pos=Position(x=x, y=y),
        hp=hp, max_hp=hp,
        attack_skill=owner.level + 9,
        defense_skill=owner.level + 4,
        owner_id=owner.id,
        owner_ref=owner,
    )
    clone.damage_min, clone.damage_max = SHADOW_CLONE_DAMAGE
    return clone


def _proc_succeeds(owner: Player, talent: str) -> bool:
    return random.randrange(SHADOW_CLONE_PROC_SIDES) < _pts(owner, talent)


def damage_roll(clone: ShadowClone) -> int:
    """`ShadowAlly.damageRoll`: 10-20, plus Shadow Blade's share of the hero's
    roll, normalised by the hero's attack delay."""
    damage = normal_int_range(*SHADOW_CLONE_DAMAGE)
    owner = clone.owner_ref
    if owner is None:
        return damage
    hero_damage = owner.adjust_damage_roll(random.randint(owner.get_damage_min(), owner.get_damage_max()))
    hero_damage = int(hero_damage / owner.get_attack_delay())
    hero_damage = java_round(SHADOW_BLADE_RATIO * _pts(owner, Talent.SHADOW_BLADE) * hero_damage)
    return damage + hero_damage if hero_damage > 0 else damage


def blade_weapon(clone: ShadowClone) -> Optional[Any]:
    """`ShadowAlly.attackProc`: Shadow Blade lets the hero's weapon proc on
    the clone's hits."""
    owner = clone.owner_ref
    if owner is None or owner.belongings.weapon is None:
        return None
    return owner.belongings.weapon if _proc_succeeds(owner, Talent.SHADOW_BLADE) else None


def armor_dr_bonus(clone: ShadowClone) -> int:
    """`ShadowAlly.drRoll`: Cloned Armor's share of the hero's armor roll."""
    owner = clone.owner_ref
    if owner is None:
        return 0
    bonus = java_round(CLONED_ARMOR_RATIO * _pts(owner, Talent.CLONED_ARMOR) * owner.dr_roll())
    return max(0, bonus)


def armor_defense_proc(clone: ShadowClone, damage: int, attacker, floor_mobs: dict,
                       tile_x: int, tile_y: int, floor, game) -> int:
    """`ShadowAlly.defenseProc`: Cloned Armor lets the hero's armor glyph proc
    on blows the clone takes."""
    owner = clone.owner_ref
    armor = getattr(getattr(owner, "belongings", None), "armor", None)
    if armor is None or not _proc_succeeds(owner, Talent.CLONED_ARMOR) or clone.has_buff("magic_immune"):
        return damage
    from app.engine.entities.armors.armor_glyphs import apply_glyph_proc
    from app.engine.game.buff_types.cleric_trinity import body_form_glyph
    add_event = getattr(game, "add_event", None)
    glyph = armor.enchantment
    if glyph is not None and glyph.type not in ("none", None):
        damage = apply_glyph_proc(
            glyph.type, clone, attacker, armor, damage, floor_mobs, tile_x, tile_y,
            floor, add_event=add_event, game=game,
        )
    lent = body_form_glyph(owner)
    if lent is not None and (glyph is None or glyph.type != lent):
        damage = apply_glyph_proc(lent, clone, attacker, armor, damage, floor_mobs, tile_x, tile_y,
                                  floor, add_event=add_event, game=game)
    if game is not None:
        from app.engine.game.cleric_spells_t3 import aura_holy_ward_block
        damage -= aura_holy_ward_block(game, clone, only=owner)
    return max(damage, 0)


def direct_to_cell(game, owner: Player, clone, x: int, y: int, texts=CLONE_DIRECT_TEXTS) -> None:
    """`DirectableAlly.directTocell`: an unseen or empty cell, or one holding
    anything but an enemy or the hero, is a position to defend; the hero's
    own cell means follow; an enemy is attacked. `texts` is the defend, follow
    and attack message."""
    floor = game._get_or_create_floor(owner.floor_id)
    occupant = game._entity_at(floor, owner.floor_id, x, y, exclude_id="")
    if (x, y) not in player_fov(game, owner) or occupant is None or (
            occupant is not owner and not is_hostile(clone, occupant)):
        clone.defend_pos = (x, y)
        clone.moving_to_defend = True
        clone.directed_target_id = None
        clone.hunting = False
        text = texts[0]
    elif occupant is owner:
        _follow(clone)
        text = texts[1]
    else:
        clone.defend_pos = None
        clone.moving_to_defend = False
        clone.directed_target_id = occupant.id
        clone.hunting = True
        text = texts[2]
    game.add_event("MESSAGE", {"text": text}, floor_id=owner.floor_id, player_id=owner.id)


def _follow(clone) -> None:
    clone.defend_pos = None
    clone.moving_to_defend = False
    clone.directed_target_id = None
    clone.hunting = False


def perfect_copy_reach(player: Player, ally) -> int:
    """`ShadowAlly.canInteract`: Perfect Copy lets the hero trade places with
    the clone from that many tiles away."""
    if isinstance(ally, ShadowClone) and ally.owner_id == player.id:
        return _pts(player, Talent.PERFECT_COPY)
    return 0
