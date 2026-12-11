# Copyright (C) 2026 ArtemNikov
#
"""What a tipped dart does to the character it hits (SPD `darts/*Dart.proc`),
and how a Charged Shot spreads it (`Dart.processChargedShot`)."""

import math
import random
from collections import deque
from functools import lru_cache
from typing import Callable, Optional

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position, is_immune, normal_int_range
from app.engine.entities.buff_type import known_types
from app.engine.entities.buffs import add_buff, remove_buff
from app.engine.entities.items.darts import (
    AdrenalineDart, BlindingDart, ChillingDart, CleansingDart, DisplacingDart, HealingDart, HolyDart,
    IncendiaryDart, ParalyticDart, PoisonDart, RotDart, ShockingDart, TippedDart,
)
from app.engine.game.cleanse import CLEANSE_DURATION, cleanse
from app.engine.game.constants import (
    ADRENALINE_DURATION,
    BLESS_DURATION,
    BLINDNESS_DURATION,
    BURNING_DURATION,
    CHARGED_SHOT_SPREAD_RADIUS,
    CHILL_DURATION,
    CHILLING_DART_DURATION,
    CLEANSE_DART_ALLY_FACTOR,
    CRIPPLE_DART_DURATION,
    DISPLACED_AWARENESS_TURNS,
    DISPLACING_DART_MAX_DISTANCE,
    DISPLACING_DART_MIN_DISTANCE,
    HEALING_DART_BASE,
    HEALING_DART_HT_FACTOR,
    HEALING_DART_PERCENT_PER_TICK,
    HOLY_DART_DEPTH_DIVISOR,
    HOLY_DART_MAX,
    HOLY_DART_MIN,
    PARALYTIC_DART_DURATION,
    POISON_DART_BASE,
    ROT_DART_BOSS_DURATION,
    ROT_DART_DURATION,
    SHOCKING_DART_DEPTH_DIVISOR,
    SHOCKING_DART_MAX,
    SHOCKING_DART_MIN,
)

Followup = Optional[Callable[[], None]]

_CURED_BY_HEALING = ("poison", "cripple", "weakness", "vulnerable", "bleeding", "blindness", "drowsy", "slow", "vertigo")
_NEIGHBOURS = tuple((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)


@lru_cache(maxsize=1)
def _positive_buff_types() -> frozenset:
    import app.engine.game.buff_icons  # noqa: F401  (attaches icon kinds)
    return frozenset(bt.key for bt in known_types().values() if getattr(bt.icon, "kind", None) == "positive")


def _max_hp(entity) -> int:
    return entity.get_total_max_hp() if hasattr(entity, "get_total_max_hp") else entity.max_hp


def _depth(game, floor_id: int) -> int:
    return game.scaling_depth(floor_id)


def _hostile_or_plain(charged: bool, same_side: bool) -> bool:
    """Most tips skip friends while a Charged Shot spreads them (`!processingChargedShot || alignments differ`)."""
    return not charged or not same_side


def _rot(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    from app.engine.game.corrosion import apply_corrosion
    from app.engine.game.dot_death import tag_dot_source

    if charged and same_side:
        return None
    props = getattr(defender, "properties", None) or []
    depth = _depth(game, floor_id)
    if "BOSS" in props or "MINIBOSS" in props:
        apply_corrosion(defender, ROT_DART_BOSS_DURATION, depth // 3)
    else:
        apply_corrosion(defender, ROT_DART_DURATION, depth)
    tag_dot_source(defender, hero.id, "corrosion")
    return None


def _incendiary(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    from app.engine.game.dot_death import tag_dot_source
    if _hostile_or_plain(charged, same_side):
        add_buff(defender.buffs, "burning", duration=BURNING_DURATION, level=1, stack_mode="extend")
        tag_dot_source(defender, hero.id, "burning")
    return None


def _adrenaline(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    if charged and defender is hero:
        return None
    if same_side:
        add_buff(defender.buffs, "adrenaline", duration=ADRENALINE_DURATION, level=1, stack_mode="extend")
    else:
        add_buff(defender.buffs, "cripple", duration=CRIPPLE_DART_DURATION, level=1, stack_mode="extend")
    return None


def _healing(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    if charged and (defender is hero or not same_side):
        return None
    defender.cleanse(_CURED_BY_HEALING)
    amount = int(HEALING_DART_HT_FACTOR * _max_hp(defender) + HEALING_DART_BASE)
    if hasattr(defender, "set_heal"):
        defender.set_heal(float(amount), HEALING_DART_PERCENT_PER_TICK, 0.0)
    else:
        from app.engine.game.mob_healing import set_heal
        set_heal(defender, amount, HEALING_DART_PERCENT_PER_TICK, 0.0)
    return None


def _chilling(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    if _hostile_or_plain(charged, same_side):
        in_water = floor.grid[defender.pos.y][defender.pos.x] == TileType.FLOOR_WATER
        duration = CHILL_DURATION if in_water else CHILLING_DART_DURATION
        add_buff(defender.buffs, "chill", duration=duration, level=1, stack_mode="extend")
    return None


def _poison(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    from app.engine.game.dot_death import tag_dot_source
    if _hostile_or_plain(charged, same_side):
        add_buff(defender.buffs, "poison", duration=POISON_DART_BASE + _depth(game, floor_id) // 2, level=1,
                 stack_mode="extend")
        tag_dot_source(defender, hero.id, "poison")
    return None


def _hurt(game, floor_id, defender, damage: int, magic: bool = False) -> int:
    dealt = defender.take_magic_damage(damage) if magic else defender.take_damage(damage)
    game.add_event("DAMAGE", {"target": defender.id, "amount": dealt}, floor_id=floor_id)
    return dealt


def _shocking(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    if _hostile_or_plain(charged, same_side):
        depth = _depth(game, floor_id) // SHOCKING_DART_DEPTH_DIVISOR
        damage = normal_int_range(SHOCKING_DART_MIN + depth, SHOCKING_DART_MAX + depth)
        if is_immune(defender, "electricity"):
            damage = math.floor(damage * 0.5 + 0.5)
        _hurt(game, floor_id, defender, damage)
        game.add_event("PLAY_SOUND", {"sound": "LIGHTNING"}, floor_id=floor_id)
    return None


def _paralytic(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    if _hostile_or_plain(charged, same_side):
        add_buff(defender.buffs, "paralysis", duration=PARALYTIC_DART_DURATION, level=1, stack_mode="extend")
    return None


def _cleansing(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    if charged and defender is hero:
        return None
    if same_side:
        cleanse(defender, CLEANSE_DURATION * CLEANSE_DART_ALLY_FACTOR)
        return None
    positive = _positive_buff_types()
    for buff in list(defender.buffs):
        if buff.type in positive and buff.type != "charged_shot":
            remove_buff(defender.buffs, buff.type)
    if not defender.is_alive or not hasattr(defender, "ai_state"):
        return None

    def forget() -> None:
        from app.engine.game.ai_spd_common import beckon
        if defender.ai_state in ("hunting", "fleeing"):
            defender.ai_state = "wandering"
        beckon(game, defender, _random_destination(game, floor, defender))

    return forget


def _random_destination(game, floor, mob) -> tuple:
    flags = floor.flags
    cells = [(x, y) for y in range(floor.height) for x in range(floor.width) if flags.passable[y][x]]
    return random.choice(cells) if cells else (mob.pos.x, mob.pos.y)


def _holy(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    if charged and defender is hero:
        return None
    if same_side:
        add_buff(defender.buffs, "bless", duration=BLESS_DURATION, level=1, stack_mode="stack")
    props = getattr(defender, "properties", None) or []
    if "UNDEAD" in props or "DEMONIC" in props:
        depth = _depth(game, floor_id) // HOLY_DART_DEPTH_DIVISOR
        _hurt(game, floor_id, defender, normal_int_range(HOLY_DART_MIN + depth, HOLY_DART_MAX + depth), magic=True)
        game.add_event("PLAY_SOUND", {"sound": "BURNING"}, floor_id=floor_id)
    elif not charged:
        add_buff(defender.buffs, "bless", duration=BLESS_DURATION, level=1, stack_mode="stack")
    return None


def _distance_map(floor, start: tuple, passable) -> dict:
    """`PathFinder.buildDistanceMap`: steps from `start` over cells `passable(x, y)` allows, 8 ways."""
    distance = {start: 0}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for dx, dy in _NEIGHBOURS:
            nx, ny = x + dx, y + dy
            if (nx, ny) in distance or not (0 <= nx < floor.width and 0 <= ny < floor.height) or not passable(nx, ny):
                continue
            distance[(nx, ny)] = distance[(x, y)] + 1
            queue.append((nx, ny))
    return distance


def _displacing(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    if charged and same_side:
        return None
    if "IMMOVABLE" in (getattr(defender, "properties", None) or []):
        return None
    from app.engine.game.boss_targets import player_fov

    flags = floor.flags
    distance = _distance_map(floor, (hero.pos.x, hero.pos.y), lambda x, y: flags.passable[y][x] or flags.avoid[y][x])
    large = "LARGE" in (getattr(defender, "properties", None) or [])
    occupied = {(m.pos.x, m.pos.y) for m in floor.mobs.values() if m.is_alive}
    occupied |= {(p.pos.x, p.pos.y) for p in game._players_on_floor(floor_id) if p.is_alive}
    seen = player_fov(game, hero)
    visible, hidden = [], []
    for (x, y), steps in distance.items():
        if (DISPLACING_DART_MIN_DISTANCE <= steps <= DISPLACING_DART_MAX_DISTANCE and flags.passable[y][x]
                and (not large or flags.open_space[y][x]) and (x, y) not in occupied):
            (visible if (x, y) in seen else hidden).append((x, y))
    pool = visible or hidden
    if not pool:
        return None
    x, y = min(pool, key=lambda c: math.hypot(defender.pos.x - c[0], defender.pos.y - c[1]))
    origin = (defender.pos.x, defender.pos.y)
    defender.pos = Position(x=x, y=y)
    defender.remove_buff("roots")
    game.add_event("TELEPORT", {"player": defender.id, "from_x": origin[0], "from_y": origin[1], "x": x, "y": y},
                   floor_id=floor_id)
    game._process_cell_press(floor, defender, floor_id)
    game._trigger_trap_if_needed(floor, defender, floor_id)
    if (x, y) not in seen:
        from app.engine.game.buff_types.mage import aware_of
        aware_of(hero, defender.id, DISPLACED_AWARENESS_TURNS)
    return None


def _blinding(game, hero, defender, floor, floor_id, charged, same_side) -> Followup:
    if _hostile_or_plain(charged, same_side):
        add_buff(defender.buffs, "blindness", duration=BLINDNESS_DURATION, level=1, stack_mode="stack")
    return None


_EFFECTS = {
    RotDart: _rot,
    IncendiaryDart: _incendiary,
    AdrenalineDart: _adrenaline,
    HealingDart: _healing,
    ChillingDart: _chilling,
    ShockingDart: _shocking,
    PoisonDart: _poison,
    CleansingDart: _cleansing,
    ParalyticDart: _paralytic,
    HolyDart: _holy,
    DisplacingDart: _displacing,
    BlindingDart: _blinding,
}



def apply_dart_effect(game, hero, dart, defender, floor, floor_id: int, charged: bool = False) -> Followup:
    """`TippedDart.proc` for `defender`; a returned callable runs once the dart's own damage has landed."""
    if not isinstance(dart, TippedDart):
        return None
    effect = _EFFECTS[type(dart)]
    return effect(game, hero, defender, floor, floor_id, charged, defender.faction == hero.faction)


def spread_charged_shot(game, hero, dart, target, cell: tuple, floor, floor_id: int) -> None:
    """`Dart.processChargedShot`: every other character within three steps of the impact takes the tip too."""
    flags = floor.flags
    reach = _distance_map(floor, cell, lambda x, y: flags.passable[y][x])
    reach = {c for c, steps in reach.items() if steps <= CHARGED_SHOT_SPREAD_RADIUS}
    chars = [m for m in floor.mobs.values() if m.is_alive]
    chars += [p for p in game._players_on_floor(floor_id) if p.is_alive]
    for ch in chars:
        if ch is target or (ch.pos.x, ch.pos.y) not in reach:
            continue
        apply_dart_effect(game, hero, dart, ch, floor, floor_id, charged=True)
