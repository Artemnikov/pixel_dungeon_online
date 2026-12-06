# Copyright (C) 2026 ArtemNikov
#
"""SPD `ClericSpell`: the spell base class, its registry and spell list.

A spell knows its own `charge_use`, `can_cast` and `on_cast`; the spells a
cleric knows come from the `spell_list` talent fold (`getSpellList`). Every
spell runs its time itself through `game.spend_hero` (a turn room's base
action cost is one turn), exactly where SPD's `onCast` spends or does not.
"""
from __future__ import annotations

from typing import Any, ClassVar, Dict, List, Optional

from app.engine.entities.items.artifacts import HolyTome
from app.engine.game.artifact_use import on_artifact_used
from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
from app.engine.entities.talent_data.tree import MAX_TALENT_TIERS

LIFE_LINK_SPELL_BUFF = "life_link_spell"
ASCENDED_FORM_BUFF = "ascended_form"

TIER_BASE_SPELLS = {1: ("guiding_light", "holy_weapon", "holy_ward")}


class ClericSpell:
    id: ClassVar[str] = ""
    tier: ClassVar[int] = 1
    targeting: ClassVar[str] = "none"
    cast_sound: ClassVar[Optional[str]] = None
    cast_animation: ClassVar[Optional[str]] = None
    cast_glow: ClassVar[Optional[str]] = None

    def charge_use(self, hero: Any) -> float:
        return 1.0

    def can_cast(self, game: Any, hero: Any) -> bool:
        return True

    def on_cast(self, game: Any, hero: Any, tome: HolyTome, tx: Optional[int], ty: Optional[int],
                item_id: Optional[str] = None) -> bool:
        raise NotImplementedError

    def present_cast(self, game: Any, hero: Any) -> None:
        if self.cast_sound:
            game.add_event("PLAY_SOUND", {"sound": self.cast_sound, "x": hero.pos.x, "y": hero.pos.y},
                           floor_id=hero.floor_id)
        if self.cast_animation:
            game.add_event(
                "PLAY_ANIMATION",
                {"player": hero.id, "animation": self.cast_animation, "glow": self.cast_glow,
                 "spell": self.id, "x": hero.pos.x, "y": hero.pos.y},
                floor_id=hero.floor_id,
            )

    def finish_cast(self, game: Any, hero: Any, tome: HolyTome) -> None:
        """SPD `ClericSpell.onSpellCast`."""
        from app.engine.game.buff_types.rogue import dispel_invisibility
        dispel_invisibility(hero)
        cost = self.charge_use(hero)
        hero.talents.fire("on_spell_cast", game, self)
        tome.spend_charge(cost, hero.level)
        on_artifact_used(game, hero)
        get_cleric_subclass_strategy(hero).spell_cast(hero, self, cost)
        for _p, _s, bt, buff in tuple(hero.buffs.hooked("spell_cast")):
            bt.spell_cast(hero, buff, game, self, cost)
        game.add_event("SPELL_CAST", {"player": hero.id, "spell": self.id, "cost": cost},
                       floor_id=hero.floor_id, source_player_id=hero.id)
        self.present_cast(game, hero)


SPELLS: Dict[str, ClericSpell] = {}
SPELL_ORDER: List[str] = []


def register_spell(cls: type) -> type:
    spell = cls()
    SPELLS[spell.id] = spell
    SPELL_ORDER.append(spell.id)
    return cls


def get_cleric_spell(spell_id: str) -> Optional[ClericSpell]:
    return SPELLS.get(spell_id)


def get_spell_list(hero: Any, tier: int) -> List[ClericSpell]:
    """SPD `ClericSpell.getSpellList`: the spells of `tier` the hero's talents and subclass give."""
    ids = list(TIER_BASE_SPELLS.get(tier, ()))
    ids.extend(sid for sid in get_cleric_subclass_strategy(hero).spells if SPELLS[sid].tier == tier)
    ids = hero.talents.fold("spell_list", ids, tier)
    return [SPELLS[sid] for sid in ids]


def known_spells(hero: Any) -> List[ClericSpell]:
    return [spell for tier in range(1, MAX_TALENT_TIERS + 1) for spell in get_spell_list(hero, tier)]


def powered_ally(game: Any, hero: Any) -> Optional[Any]:
    """SPD `PowerOfMany.getPoweredAlly`: the hero's ally (an NPC or another player) carrying `PowerBuff`."""
    for mob in game._get_or_create_floor(hero.floor_id).mobs.values():
        if not mob.is_alive:
            continue
        buff = mob.get_buff("power_of_many")
        if buff is not None and (buff.source_id == hero.id or getattr(mob, "owner_id", None) == hero.id):
            return mob
    for other in game._players_on_floor(hero.floor_id):
        buff = other.get_buff("power_of_many")
        if other is not hero and other.is_alive and buff is not None and buff.source_id == hero.id:
            return other
    return None


def life_linked_ally(game: Any, hero: Any) -> Optional[Any]:
    """The powered ally when it carries `LifeLinkSpellBuff` (the spells that duplicate onto it)."""
    ally = powered_ally(game, hero)
    return ally if ally is not None and ally.has_buff(LIFE_LINK_SPELL_BUFF) else None
