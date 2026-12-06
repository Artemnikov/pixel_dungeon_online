# Copyright (C) 2026 ArtemNikov
#
"""Ascended Form spells: `actors/hero/spells/{DivineIntervention,Judgement,Flash}.java`."""
from __future__ import annotations

from collections import deque
from typing import Any, List, Tuple

from app.engine.entities.base import Position, chebyshev_distance, is_hostile
from app.engine.entities.buffs import add_buff, get_buff, remove_roots
from app.engine.entities.talent_enum import Talent
from app.engine.game.boss_targets import player_fov
from app.engine.game.buff_types.cleric_ascended import DIVINE_SHIELD, extend_ascended, set_ascended_shield
from app.engine.game.cleric_spell_base import ASCENDED_FORM_BUFF, ClericSpell, register_spell
from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
from app.engine.game.constants import (
    DIVINE_INTERVENTION_CHARGE,
    DIVINE_INTERVENTION_EXTEND_BASE,
    DIVINE_INTERVENTION_SHIELD_BASE,
    DIVINE_INTERVENTION_SHIELD_PER_POINT,
    FLASH_BASE_RANGE,
    FLASH_CHARGE,
    JUDGEMENT_CASTS_DIVISOR,
    JUDGEMENT_CHARGE,
    JUDGEMENT_DAMAGE_BASE,
    JUDGEMENT_DAMAGE_PER_POINT,
    PERMANENT_BUFF_DURATION,
    ASCENDED_FORM_SHIELD_PRIORITY,
)
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.mage_ability_base import hero_damage_int_range
from app.engine.game.visited_cells import is_visited_or_mapped
from app.engine.systems.combat import deal_zap_damage

NEIGHBOURS8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]
CANT_REACH = "You can't teleport there."
INVALID_TARGET = "You can't flash there!"


def _pts(hero, talent):
    return hero.talents.points(talent)


def _ascend(hero):
    return get_buff(hero.buffs, ASCENDED_FORM_BUFF)


def _message(game, hero, text: str) -> None:
    game.add_event("MESSAGE", {"text": text, "color": "warning"}, player_id=hero.id)


@register_spell
class DivineIntervention(ClericSpell):
    id = "divine_intervention"
    tier = 4

    def charge_use(self, hero) -> float:
        return float(DIVINE_INTERVENTION_CHARGE)

    def can_cast(self, game, hero) -> bool:
        buff = _ascend(hero)
        return _pts(hero, Talent.DIVINE_INTERVENTION) > 0 and buff is not None and not buff.state.divine_intervention_cast

    def on_cast(self, game, hero, tome, tx, ty, item_id=None) -> bool:
        pts = _pts(hero, Talent.DIVINE_INTERVENTION)
        shield = DIVINE_INTERVENTION_SHIELD_BASE + DIVINE_INTERVENTION_SHIELD_PER_POINT * pts
        floor = game._get_or_create_floor(hero.floor_id)
        allies: List[Any] = [m for m in floor.mobs.values() if m.is_alive and m.faction == hero.faction]
        allies += [p for p in game._players_on_floor(hero.floor_id)
                   if p is not hero and p.is_alive and not p.is_downed]
        for ch in allies:
            add_buff(ch.buffs, DIVINE_SHIELD, PERMANENT_BUFF_DURATION, 1, hero.id)
            existing = ch.get_shield(DIVINE_SHIELD)
            if existing is None:
                ch.add_shield(DIVINE_SHIELD, shield, priority=ASCENDED_FORM_SHIELD_PRIORITY, decay=0)
            elif existing.amount <= shield:
                existing.amount = shield
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        buff = _ascend(hero)
        set_ascended_shield(hero, shield)
        buff.state.divine_intervention_cast = True
        extend_ascended(buff, DIVINE_INTERVENTION_EXTEND_BASE + pts)
        return True


@register_spell
class Judgement(ClericSpell):
    id = "judgement"
    tier = 4

    def charge_use(self, hero) -> float:
        return float(JUDGEMENT_CHARGE)

    def can_cast(self, game, hero) -> bool:
        return _pts(hero, Talent.JUDGEMENT) > 0 and _ascend(hero) is not None

    def on_cast(self, game, hero, tome, tx, ty, item_id=None) -> bool:
        buff = _ascend(hero)
        base = JUDGEMENT_DAMAGE_BASE + JUDGEMENT_DAMAGE_PER_POINT * _pts(hero, Talent.JUDGEMENT)
        base += java_round(base * buff.state.spell_casts / JUDGEMENT_CASTS_DIVISOR)
        floor = game._get_or_create_floor(hero.floor_id)
        fov = player_fov(game, hero)
        strategy = get_cleric_subclass_strategy(hero)
        for ch in list(floor.mobs.values()):
            if not ch.is_alive or not is_hostile(hero, ch) or (ch.pos.x, ch.pos.y) not in fov:
                continue
            dealt = deal_zap_damage(ch, hero_damage_int_range(hero, base, 2 * base))
            game.add_event("DAMAGE", {"target": ch.id, "amount": dealt, "projectile": "judgement",
                                      "source_x": hero.pos.x, "source_y": hero.pos.y}, floor_id=floor.floor_id)
            if not ch.is_alive:
                game._finish_kill(hero, ch, floor, floor.floor_id)
            else:
                strategy.illuminate(ch)
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        buff.state.spell_casts = 0
        return True


def _reaches(floor, src: Tuple[int, int], dst: Tuple[int, int]) -> bool:
    """`PathFinder.buildDistanceMap(pos, passable | avoid)` reaching the hero."""
    flags = floor.flags
    seen = {dst}
    queue = deque([dst])
    while queue:
        x, y = queue.popleft()
        if (x, y) == src:
            return True
        for dx, dy in NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in seen or not (0 <= nx < floor.width and 0 <= ny < floor.height):
                continue
            if flags.passable[ny][nx] or flags.avoid[ny][nx]:
                seen.add((nx, ny))
                queue.append((nx, ny))
    return False


def teleport_to_location(game, hero, floor, x: int, y: int) -> bool:
    """`ScrollOfTeleportation.teleportToLocation` for the hero."""
    flags = floor.flags
    occupied = any(m.is_alive and (m.pos.x, m.pos.y) == (x, y) for m in floor.mobs.values()) or any(
        p is not hero and p.is_alive and not p.is_downed and (p.pos.x, p.pos.y) == (x, y)
        for p in game._players_on_floor(floor.floor_id))
    if (not (flags.passable[y][x] or flags.avoid[y][x]) or occupied
            or not _reaches(floor, (hero.pos.x, hero.pos.y), (x, y))):
        _message(game, hero, CANT_REACH)
        return False
    from_x, from_y = hero.pos.x, hero.pos.y
    hero.pos = Position(x=x, y=y)
    remove_roots(hero)
    game._invalidate_fov_cache()
    game.add_event("TELEPORT", {"player": hero.id, "from_x": from_x, "from_y": from_y, "x": x, "y": y},
                   floor_id=floor.floor_id)
    from app.engine.game.terrain_effects import press_cell
    press_cell(floor, (x, y), hero, game=game)
    game._trigger_trap_if_needed(floor, hero, floor.floor_id)
    return True


@register_spell
class Flash(ClericSpell):
    id = "flash"
    tier = 4
    targeting = "cell"

    def charge_use(self, hero) -> float:
        buff = _ascend(hero)
        return float(FLASH_CHARGE + (buff.state.flash_casts if buff is not None else 0))

    def can_cast(self, game, hero) -> bool:
        return _pts(hero, Talent.FLASH) > 0 and _ascend(hero) is not None

    def on_cast(self, game, hero, tome, tx, ty, item_id=None) -> bool:
        if tx is None or ty is None:
            return False
        floor = game._get_or_create_floor(hero.floor_id)
        if (not (0 <= tx < floor.width and 0 <= ty < floor.height) or floor.flags.solid[ty][tx]
                or not is_visited_or_mapped(game, hero, floor, tx, ty)
                or chebyshev_distance(hero.pos.x, hero.pos.y, tx, ty) > FLASH_BASE_RANGE + _pts(hero, Talent.FLASH)):
            _message(game, hero, INVALID_TARGET)
            return False
        if not teleport_to_location(game, hero, floor, tx, ty):
            return False
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        _ascend(hero).state.flash_casts += 1
        return True
