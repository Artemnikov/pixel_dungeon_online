# Copyright (C) 2026 ArtemNikov
#
"""Helpers shared by the Holy Tome spells."""
from __future__ import annotations

from typing import Any, Optional

from app.engine.entities.player import Player
from app.engine.game.armor_ability_base import resolve_target_entity
from app.engine.game.boss_targets import player_fov
from app.engine.game.mage_ability_base import hero_damage_int_range
from app.engine.systems.combat import deal_zap_damage
from app.engine.systems.spd_ballistica import MAGIC_BOLT, Ballistica, char_lookup


def refuse(game: Any, hero: Player, text: str = "") -> bool:
    """A refused cast: SPD's GLog message, no time, no charge."""
    if text:
        game.add_event("MESSAGE", {"text": text, "color": "warning"}, player_id=hero.id)
    game.spend_hero(hero, 0.0)
    return False


def char_at(game: Any, hero: Player, floor: Any, x: Optional[int], y: Optional[int]) -> Optional[Any]:
    """`Actor.findChar(cell)`: the living character on a cell, the hero included."""
    if x is None or y is None:
        return None
    if (x, y) == (hero.pos.x, hero.pos.y):
        return hero
    return resolve_target_entity(game, hero, floor, x, y)


def bolt(game: Any, hero: Player, floor: Any, tx: int, ty: int, flags: int = MAGIC_BOLT) -> Ballistica:
    return Ballistica((hero.pos.x, hero.pos.y), (tx, ty), flags, floor, char_lookup(game, floor, hero.floor_id))


def sees(game: Any, hero: Player, x: int, y: int) -> bool:
    """`Dungeon.level.heroFOV[cell]`."""
    return (x, y) in player_fov(game, hero)


def is_ally(hero: Player, ch: Any) -> bool:
    """`ch.alignment == Alignment.ALLY`, from the caster's side."""
    return ch is hero or ch.faction == hero.faction


def max_hp_of(ch: Any) -> int:
    return ch.get_total_max_hp() if isinstance(ch, Player) else ch.max_hp


def hurt(game: Any, hero: Player, floor: Any, ch: Any, amount: int, **event: Any) -> int:
    """`ch.damage(amount, spell)`: magic damage that no armor reduces; a mob it kills dies to the hero."""
    dealt = deal_zap_damage(ch, amount, hero)
    game.add_event("DAMAGE", {"target": ch.id, "amount": dealt, "holy": True, **event}, floor_id=floor.floor_id)
    if not ch.is_alive and not isinstance(ch, Player):
        game._finish_kill(hero, ch, floor, floor.floor_id)
    return dealt


def hero_damage(lo: int, hi: int, hero: Player) -> int:
    return hero_damage_int_range(hero, lo, hi)
