# Copyright (C) 2026 ArtemNikov
#
"""Cleric buffs of Ascended Form (`actors/hero/abilities/cleric/AscendedForm.java`)
and Divine Intervention (`actors/hero/spells/DivineIntervention.java`)."""
from dataclasses import dataclass

from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import get_buff, remove_buff
from app.engine.game.cleric_spell_base import ASCENDED_FORM_BUFF
from app.engine.game.constants import (
    ASCENDED_FORM_DURATION,
    ASCENDED_FORM_SHIELD,
    ASCENDED_FORM_SHIELD_PRIORITY,
    ASCENDED_FORM_SPELL_SHIELD_PER_CHARGE,
    ASCENDED_FORM_UNARMED_REACH,
    ASCENDED_FORM_WEAPON_REACH_BONUS,
)

DIVINE_SHIELD = "divine_shield"


def _owned_shield(entity, key: str, priority: int):
    return entity.get_shield(key) or entity.add_shield(key, 0, priority=priority, decay=0)


def set_ascended_shield(hero, amount: int) -> None:
    """`ShieldBuff.setShield`: raises the shield to `amount`, never lowers it."""
    shield = _owned_shield(hero, ASCENDED_FORM_BUFF, ASCENDED_FORM_SHIELD_PRIORITY)
    if shield.amount <= amount:
        shield.amount = amount


def ascended_shielding(hero) -> int:
    shield = hero.get_shield(ASCENDED_FORM_BUFF)
    return shield.amount if shield is not None else 0


def reset_ascended(hero, buff) -> None:
    """`AscendBuff.reset`."""
    set_ascended_shield(hero, ASCENDED_FORM_SHIELD)
    buff.state.left = ASCENDED_FORM_DURATION


def extend_ascended(buff, amount: int) -> None:
    """`AscendBuff.extend`."""
    buff.state.left += amount


@dataclass(slots=True)
class AscendState:
    left: int = ASCENDED_FORM_DURATION
    spell_casts: int = 0
    flash_casts: int = 0
    divine_intervention_cast: bool = False


@register
class AscendBuff(BuffType):
    """`AscendedForm.AscendBuff`: a 30 point shield for 10 turns; spells cast meanwhile
    grow its shield and Judgement; the hero reaches two tiles further."""

    key = ASCENDED_FORM_BUFF
    State = AscendState

    def player_turn(self, game, player, buff):
        buff.state.left -= 1
        if buff.state.left <= 0:
            remove_buff(player.buffs, self.key)
            for ch in _divine_shielded(game, player):
                clear_divine_shield(ch)

    def on_detach(self, entity, buff):
        entity.shields = [s for s in entity.shields if s.name != ASCENDED_FORM_BUFF]

    def spell_cast(self, entity, buff, game, spell, charge_use):
        buff.state.spell_casts += 1
        shield = _owned_shield(entity, ASCENDED_FORM_BUFF, ASCENDED_FORM_SHIELD_PRIORITY)
        shield.amount += int(ASCENDED_FORM_SPELL_SHIELD_PER_CHARGE * charge_use)
        shield.partial = 0.0

    def melee_reach(self, entity, buff, reach):
        if entity.belongings.attacking_weapon() is None:
            return max(reach, ASCENDED_FORM_UNARMED_REACH)
        return reach + ASCENDED_FORM_WEAPON_REACH_BONUS


def _divine_shielded(game, hero):
    chars = list(game.players.values())
    for floor in game.floors.values():
        chars.extend(floor.mobs.values())
    return [ch for ch in chars if ch is not hero
            and (b := get_buff(ch.buffs, DIVINE_SHIELD)) is not None and b.source_id == hero.id]


def clear_divine_shield(entity) -> None:
    entity.shields = [s for s in entity.shields if s.name != DIVINE_SHIELD]
    remove_buff(entity.buffs, DIVINE_SHIELD)


@register
class DivineShield(BuffType):
    """`DivineIntervention.DivineShield`: an ally's shield that lasts while the caster's Ascended Form does."""

    key = DIVINE_SHIELD

    def _check(self, game, entity, buff):
        caster = game.players.get(buff.source_id)
        if (caster is None or get_buff(caster.buffs, ASCENDED_FORM_BUFF) is None
                or entity.get_shield(DIVINE_SHIELD) is None):
            clear_divine_shield(entity)

    def player_turn(self, game, player, buff):
        self._check(game, player, buff)

    def mob_act(self, game, mob, buff, floor, floor_id):
        self._check(game, mob, buff)
