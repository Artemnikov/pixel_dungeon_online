# Copyright (C) 2026 ArtemNikov
#
"""The Power of Many spells (SPD `actors/hero/spells/`): Beaming Ray, Life Link, Stasis."""
from __future__ import annotations

import math
from typing import Any, Optional

from app.engine.entities.base import Position, is_hostile
from app.engine.entities.player import Player
from app.engine.entities.buff_type import buff_type
from app.engine.entities.talent_enum import Talent
from app.engine.game.buff_types.cleric_power import (
    BEAMING_RAY_BOOST,
    LIFE_LINK_PACT,
    LIFE_LINK_SPELL_BUFF,
    STASIS_BUFF,
)
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.cleric_power_of_many import NEIGHBOURS8, _hero_sees, _occupied, _walkable, release_stasis_ally, stasis_ally
from app.engine.game.cleric_spell_base import ClericSpell, powered_ally, register_spell
from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
from app.engine.game.constants import (
    ACTOR_TICK,
    BEAMING_RAY_BOOST_DURATION,
    BEAMING_RAY_ENEMY_RADIUS,
    BEAMING_RAY_RANGE_PER_POINT,
    LIFE_LINK_BASE_DURATION,
    LIFE_LINK_COST,
    LIFE_LINK_DURATION_PER_POINT,
    STASIS_BASE_DURATION,
    STASIS_COST,
    STASIS_DURATION_PER_POINT,
)

NO_SPACE = "There's no space for your ally to appear there."
OUT_OF_RANGE = "That location is out of range."


def _pts(hero: Any, talent: str) -> int:
    return hero.talents.points(talent)


def _has_ally(game: Any, hero: Any) -> bool:
    return powered_ally(game, hero) is not None or stasis_ally(hero) is not None


def _message(game: Any, hero: Any, text: str) -> None:
    game.add_event("MESSAGE", {"text": text, "color": "warning"}, player_id=hero.id)


def _true_distance(ax: int, ay: int, bx: int, by: int) -> float:
    return math.hypot(ax - bx, ay - by)


def _ray(game: Any, hero: Any, beam: str, sx: int, sy: int, tx: int, ty: int) -> None:
    game.add_event(
        "RANGED_ATTACK",
        {"source": hero.id, "x": sx, "y": sy, "target_x": tx, "target_y": ty,
         "projectile": None, "beam_type": beam, "sound": "RAY"},
        floor_id=hero.floor_id,
    )


def _link_pact(hero: Any, entity: Any, partner: Any, duration: float) -> None:
    pact = entity.add_buff(LIFE_LINK_PACT, duration=duration, stack_mode="extend")
    pact.state.partner = partner


@register_spell
class BeamingRay(ClericSpell):
    """`BeamingRay`: beam the Light Ally to a cell, send it at the foe there (or the
    farthest within 4 tiles of the landing) and boost its damage against it."""
    id = "beaming_ray"
    tier = 4
    targeting = "cell"
    cast_sound = "RAY"

    def can_cast(self, game: Any, hero: Any) -> bool:
        return _has_ally(game, hero)

    def _landing(self, game: Any, hero: Any, floor: Any, ally: Any, tx: int, ty: int) -> Optional[tuple]:
        if not (1 <= tx < floor.width - 1 and 1 <= ty < floor.height - 1):
            return None
        floor_id = hero.floor_id
        if not (floor.flags.solid[ty][tx] or not _hero_sees(game, hero, tx, ty)
                or _occupied(game, floor, floor_id, tx, ty)):
            return tx, ty
        best = None
        for dx, dy in NEIGHBOURS8:
            x, y = tx + dx, ty + dy
            if not (0 <= x < floor.width and 0 <= y < floor.height):
                continue
            if _occupied(game, floor, floor_id, x, y) or not _hero_sees(game, hero, x, y):
                continue
            if not _walkable(floor, x, y, getattr(ally, "flying", False)):
                continue
            if best is None or _true_distance(*best, ally.pos.x, ally.pos.y) > _true_distance(x, y, ally.pos.x, ally.pos.y):
                best = (x, y)
        return best

    def on_cast(self, game: Any, hero: Any, tome: Any, tx: Optional[int], ty: Optional[int], item_id: Optional[str] = None) -> bool:
        if tx is None or ty is None:
            return False
        floor = game._get_or_create_floor(hero.floor_id)
        floor_id = hero.floor_id
        powered = powered_ally(game, hero)
        ally = powered if powered is not None else hero
        landing = self._landing(game, hero, floor, ally, tx, ty)
        if landing is None:
            _message(game, hero, NO_SPACE)
            return False
        stored = stasis_ally(hero) if powered is None else None
        if stored is not None:
            ally = stored
        points = _pts(hero, Talent.BEAMING_RAY)
        reach = BEAMING_RAY_RANGE_PER_POINT * points
        if "IMMOVABLE" in getattr(ally, "properties", ()):
            reach //= 2
        if max(abs(ally.pos.x - landing[0]), abs(ally.pos.y - landing[1])) > reach:
            _message(game, hero, OUT_OF_RANGE)
            return False

        victim = game._entity_at(floor, floor_id, tx, ty, exclude_id=hero.id)
        target = victim if victim is not None and victim.is_alive and is_hostile(hero, victim) else None
        if target is not None:
            get_cleric_subclass_strategy(hero).illuminate(target)

        if stored is not None:
            stored.pos = Position(x=landing[0], y=landing[1])
            floor.mobs[stored.id] = stored
            pact = stored.get_buff(LIFE_LINK_PACT)
            hero.remove_buff(STASIS_BUFF)
            _ray(game, hero, "sun_ray", hero.pos.x, hero.pos.y, landing[0], landing[1])
            if pact is not None:
                _link_pact(hero, hero, stored, pact.remaining)
        else:
            _ray(game, hero, "sun_ray", ally.pos.x, ally.pos.y, landing[0], landing[1])
        ally.pos = Position(x=landing[0], y=landing[1])
        if isinstance(ally, Player):
            game._invalidate_fov_cache()
            game.add_event("TELEPORT", {"player": ally.id, "x": ally.pos.x, "y": ally.pos.y}, floor_id=floor_id)
        else:
            game.add_event("TELEPORT", {"mob": ally.id, "x": ally.pos.x, "y": ally.pos.y}, floor_id=floor_id)

        if target is None:
            for mob in floor.mobs.values():
                if (mob.is_alive and is_hostile(hero, mob) and mob is not ally
                        and max(abs(mob.pos.x - landing[0]), abs(mob.pos.y - landing[1])) <= BEAMING_RAY_ENEMY_RADIUS):
                    if target is None or _true_distance(target.pos.x, target.pos.y, ally.pos.x, ally.pos.y) \
                            < _true_distance(mob.pos.x, mob.pos.y, ally.pos.x, ally.pos.y):
                        target = mob

        boost = ally.add_buff(BEAMING_RAY_BOOST, duration=BEAMING_RAY_BOOST_DURATION, stack_mode="extend")
        boost.state.points = points
        if target is not None:
            if hasattr(ally, "directed_target_id"):
                ally.defend_pos = None
                ally.moving_to_defend = False
                ally.directed_target_id = target.id
                ally.hunting = True
            boost.state.target_id = target.id
        else:
            boost.state.target_id = None
            if hasattr(ally, "defend_pos"):
                ally.defend_pos = None
                ally.moving_to_defend = False

        game.spend_hero(hero, ACTOR_TICK)
        self.finish_cast(game, hero, tome)
        return True


@register_spell
class LifeLinkSpell(ClericSpell):
    """`LifeLinkSpell`: hero and ally share every hit; the ally also takes less and
    the Cleric's lesser spells land on both."""
    id = "life_link"
    tier = 4
    cast_sound = "RAY"

    def charge_use(self, hero: Any) -> float:
        return LIFE_LINK_COST

    def can_cast(self, game: Any, hero: Any) -> bool:
        return _has_ally(game, hero)

    def on_cast(self, game: Any, hero: Any, tome: Any, tx: Optional[int], ty: Optional[int], item_id: Optional[str] = None) -> bool:
        points = _pts(hero, Talent.LIFE_LINK)
        duration = java_round(LIFE_LINK_BASE_DURATION + LIFE_LINK_DURATION_PER_POINT * points)
        ally = powered_ally(game, hero)
        if ally is not None:
            _ray(game, hero, "health_ray", hero.pos.x, hero.pos.y, ally.pos.x, ally.pos.y)
            _link_pact(hero, hero, ally, duration)
        else:
            ally = stasis_ally(hero)
            _ray(game, hero, "health_ray", hero.pos.x, hero.pos.y, hero.pos.x, hero.pos.y)
        _link_pact(hero, ally, hero, duration)
        link = ally.add_buff(LIFE_LINK_SPELL_BUFF, duration=duration, stack_mode="extend")
        link.state.points = points
        game.spend_hero(hero, ACTOR_TICK)
        self.finish_cast(game, hero, tome)
        return True


@register_spell
class Stasis(ClericSpell):
    """`Stasis`: hold the Light Ally inside the Cleric, its positive effects frozen;
    casting again (free) lets it out."""
    id = "stasis"
    tier = 4
    cast_sound = "TELEPORT"

    def charge_use(self, hero: Any) -> float:
        return 0.0 if hero.has_buff(STASIS_BUFF) else STASIS_COST

    def can_cast(self, game: Any, hero: Any) -> bool:
        ally = powered_ally(game, hero)
        return (ally is not None and not isinstance(ally, Player)) or hero.has_buff(STASIS_BUFF)

    def on_cast(self, game: Any, hero: Any, tome: Any, tx: Optional[int], ty: Optional[int], item_id: Optional[str] = None) -> bool:
        self.finish_cast(game, hero, tome)
        buff = hero.get_buff(STASIS_BUFF)
        if buff is not None:
            release_stasis_ally(game, hero, buff)
            game.spend_hero(hero, 0.0)
            return True

        ally = powered_ally(game, hero)
        floor = game._get_or_create_floor(hero.floor_id)
        game.add_event(
            "RANGED_ATTACK",
            {"source": hero.id, "x": hero.pos.x, "y": hero.pos.y, "target_x": ally.pos.x, "target_y": ally.pos.y,
             "projectile": "light_missile", "sound": "TELEPORT"},
            floor_id=hero.floor_id,
        )
        floor.mobs.pop(ally.id, None)
        for held in tuple(ally.buffs):
            if buff_type(held.type).negative:
                ally.remove_buff(held.type)
        pact = hero.get_buff(LIFE_LINK_PACT)
        if pact is not None and pact.state.partner is ally:
            hero.remove_buff(LIFE_LINK_PACT)
        points = _pts(hero, Talent.STASIS)
        stasis = hero.add_buff(STASIS_BUFF, duration=STASIS_BASE_DURATION + STASIS_DURATION_PER_POINT * points,
                               stack_mode="extend")
        stasis.state.ally = ally
        game.spend_hero(hero, ACTOR_TICK)
        return True
