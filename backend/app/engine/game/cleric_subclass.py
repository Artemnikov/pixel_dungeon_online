# Copyright (C) 2026 ArtemNikov
#
"""Priest and Paladin: what `hero.subClass` changes in the Cleric's kit.

SPD branches on `hero.subClass` inside each spell; the strategy objects keep
those branches out of the spell bodies. Mirrors DuelistSubclassStrategy.
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from app.engine.entities.buffs import add_buff, remove_buff
from app.engine.entities.subclasses import Subclass
from app.engine.game.constants import (
    HOLY_AURA_MAX_TURNS,
    HOLY_AURA_TURNS_PER_CHARGE,
    HOLY_WARD_BLOCK,
    HOLY_WARD_BLOCK_PALADIN,
    HOLY_WEAPON_DAMAGE,
    HOLY_WEAPON_DAMAGE_PALADIN,
    PERMANENT_BUFF_DURATION,
    PRIEST_ILLUMINATED_BASE_DAMAGE,
)

HOLY_AURA_BUFFS = {"holy_weapon": "holy_weapon", "holy_ward": "holy_ward"}


def _resolve_subclass(hero: Any) -> Optional[str]:
    return hero.subclass_info.subclass


class ClericSubclassStrategy:
    """A Cleric with no subclass."""

    spells: Tuple[str, ...] = ()
    priest: bool = False
    paladin: bool = False
    holy_weapon_damage: int = HOLY_WEAPON_DAMAGE
    holy_ward_block: int = HOLY_WARD_BLOCK

    def illuminate(self, target: Any) -> None:
        """Priest: `Buff.affect(ch, GuidingLight.Illuminated.class)`."""

    def spell_cast(self, hero: Any, spell: Any, charge_use: float) -> None:
        """`ClericSpell.onSpellCast`: the subclass's reaction to a cast spell."""

    def detonate_illuminated(self, game: Any, hero: Any, target: Any) -> None:
        """`Wand.wandProc`: a Priest's zap detonates an Illuminated target."""


class PriestStrategy(ClericSubclassStrategy):
    spells = ("radiance",)
    priest = True

    def detonate_illuminated(self, game: Any, hero: Any, target: Any) -> None:
        if remove_buff(target.buffs, "illuminated") is not None:
            from app.engine.game.cleric_spell_util import hurt
            hurt(game, hero, game._get_or_create_floor(hero.floor_id), target,
                 PRIEST_ILLUMINATED_BASE_DAMAGE + hero.level)

    def illuminate(self, target: Any) -> None:
        add_buff(target.buffs, "illuminated", PERMANENT_BUFF_DURATION, stack_mode="extend")


class PaladinStrategy(ClericSubclassStrategy):
    spells = ("smite",)
    paladin = True
    holy_weapon_damage = HOLY_WEAPON_DAMAGE_PALADIN
    holy_ward_block = HOLY_WARD_BLOCK_PALADIN

    def spell_cast(self, hero: Any, spell: Any, charge_use: float) -> None:
        """Every other spell extends the Holy Weapon and Holy Ward by 10 turns per charge."""
        for buff_key, spell_id in HOLY_AURA_BUFFS.items():
            buff = hero.get_buff(buff_key)
            if buff is not None and spell.id != spell_id:
                buff.remaining = min(HOLY_AURA_MAX_TURNS, buff.remaining + HOLY_AURA_TURNS_PER_CHARGE * charge_use)
                buff.duration = max(buff.duration, buff.remaining)


_BASE = ClericSubclassStrategy()
_SUBCLASS_STRATEGIES: Dict[Optional[str], ClericSubclassStrategy] = {
    Subclass.PRIEST: PriestStrategy(),
    Subclass.PALADIN: PaladinStrategy(),
}


def get_cleric_subclass_strategy(hero: Any) -> ClericSubclassStrategy:
    return _SUBCLASS_STRATEGIES.get(_resolve_subclass(hero), _BASE)
