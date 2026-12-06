# Copyright (C) 2026 ArtemNikov
#
"""Tier 3 Holy Tome spells (`actors/hero/spells/`: Cleanse, Radiance, Smite, LayOnHands, AuraOfProtection,
WallOfLight, HolyLance, HallowedGround, MnemonicPrayer)."""
from __future__ import annotations

import math
import struct
import time
from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.buff_type import buff_type, canonical_buff
from app.engine.entities.buffs import add_buff
from app.engine.entities.player import Player
from app.engine.entities.talent_enum import Talent
from app.engine.game.boss_targets import player_fov
from app.engine.game.buff_types.cleric_t3 import (
    AURA_OF_PROTECTION,
    LANCE_COOLDOWN,
    SMITE_TRACKER,
)
from app.engine.game.charm import inc_barrier, is_charmed_by, set_barrier
from app.engine.game.cleanse import negative_buff_types
from app.engine.game.cleric_blobs import (
    blob_cells_event,
    chars_at,
    clear_light_wall,
    hallowed_effect,
    hallowed_id,
    is_powered_by,
    life_linked_pair,
    light_wall_id,
    hero_light_wall_volume,
    light_wall_volume,
    max_hp_of,
    seed_hallowed,
    seed_light_wall,
)
from app.engine.game.cleric_spell_base import (
    ASCENDED_FORM_BUFF,
    LIFE_LINK_SPELL_BUFF,
    ClericSpell,
    life_linked_ally,
    register_spell,
)
from app.engine.game.cleric_spell_util import bolt, char_at, hero_damage, hurt, refuse
from app.engine.game.cleric_spells_t1 import illuminate
from app.engine.game.constants import (
    TICKS_PER_TURN,
    AURA_OF_PROTECTION_COST,
    AURA_OF_PROTECTION_DISTANCE,
    AURA_OF_PROTECTION_DURATION,
    AURA_OF_PROTECTION_GLYPH_BASE,
    AURA_OF_PROTECTION_GLYPH_PER_POINT,
    AURA_OF_PROTECTION_REDUCTION_BASE,
    AURA_OF_PROTECTION_REDUCTION_PER_POINT,
    CLEANSE_COST,
    CLEANSE_IMMUNITY_PER_POINT,
    CLEANSE_SHIELD_PER_POINT,
    HALLOWED_GROUND_COST,
    HALLOWED_GROUND_VOLUME,
    HOLY_LANCE_COOLDOWN,
    HOLY_LANCE_COST,
    HOLY_LANCE_MAX_BASE,
    HOLY_LANCE_MAX_PER_POINT,
    HOLY_LANCE_MIN_BASE,
    HOLY_LANCE_MIN_PER_POINT,
    LAY_ON_HANDS_BASE,
    LAY_ON_HANDS_PER_POINT,
    LAY_ON_HANDS_SHIELD_CAP_FACTOR,
    MNEMONIC_PRAYER_BASE,
    MNEMONIC_PRAYER_COST,
    RADIANCE_BONUS_DAMAGE,
    RADIANCE_COST,
    RADIANCE_LIGHT_DURATION,
    RADIANCE_LIGHT_VIEW_THRESHOLD,
    RADIANCE_PARALYSIS,
    SMITE_COST,
    SMITE_MAX_BASE,
    SMITE_MIN_BASE,
    WALL_OF_LIGHT_COST,
    WALL_OF_LIGHT_VOLUME,
)
from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
from app.engine.game.duelist_weapon_skills import can_attack, hero_attack
from app.engine.game.terrain_effects import press_cell
from app.engine.systems.spd_ballistica import MAGIC_BOLT, PROJECTILE, Ballistica, char_lookup

NO_TARGET = "There is no target there."
INVALID_TARGET = "You can't target that location."
INVALID_ENEMY = "You can't target that enemy."
SELF_TARGET = "You can't target yourself!"
WALL_EARLY_END = "You dispel the wall of light."
CIRCLE8: Tuple[Tuple[int, int], ...] = ((-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0))
NEIGHBOURS8 = CIRCLE8
Cell = Tuple[int, int]


def _pts(hero: Any, talent: str) -> int:
    return hero.talents.points(talent)


def _f32(value: float) -> float:
    return struct.unpack("f", struct.pack("f", value))[0]


def _round_half_up(value: float) -> int:
    return int(math.floor(value + 0.5))


def _undead_or_demonic(ch: Any) -> bool:
    props = getattr(ch, "properties", None) or ()
    return "UNDEAD" in props or "DEMONIC" in props


def _enemy_of(hero: Player, ch: Any) -> bool:
    return ch is not hero and ch.faction != hero.faction


def _living_chars(game: Any, hero: Player, floor: Any) -> List[Any]:
    return list(chars_at(floor, {p.id: p for p in game._players_on_floor(hero.floor_id)}).values())


def _heal(game: Any, hero: Player, ch: Any, amount: int) -> None:
    game.add_event("HEAL", {"target": ch.id, "amount": amount}, floor_id=hero.floor_id)


def _allies_in_fov(game: Any, hero: Player, floor: Any) -> List[Any]:
    """The hero's `alignment == ALLY` characters in `heroFOV`: her mobs and the other players."""
    fov = player_fov(game, hero)
    return [ch for ch in _living_chars(game, hero, floor)
            if ch is not hero and ch.faction == hero.faction and (ch.pos.x, ch.pos.y) in fov]


def _spend_swing(game: Any, hero: Player, turns: float) -> None:
    """`hero.spendAndNext(turns)` of an attack: in a real-time room it also holds back her next swing."""
    game.spend_hero(hero, turns)
    if turns > 0:
        hero.last_attack_time = time.time()


@register_spell
class Cleanse(ClericSpell):
    id = "cleanse"
    tier = 3
    targeting = "none"
    cast_sound = "READ"
    cast_animation = "operate"

    def charge_use(self, hero):
        return CLEANSE_COST

    def can_cast(self, game, hero):
        return _pts(hero, Talent.CLEANSE) > 0

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        floor = game._get_or_create_floor(hero.floor_id)
        pts = _pts(hero, Talent.CLEANSE)
        affected = [hero] + _allies_in_fov(game, hero, floor)
        ally = life_linked_ally(game, hero)
        if ally is not None and ally not in affected:
            affected.append(ally)
        negative = negative_buff_types()
        for ch in affected:
            ch.cleanse([b.type for b in ch.buffs if b.type in negative])
            if pts > 1:
                add_buff(ch.buffs, "cleanse", CLEANSE_IMMUNITY_PER_POINT * (pts - 1), level=1, stack_mode="extend")
            set_barrier(ch, CLEANSE_SHIELD_PER_POINT * pts)
            game.add_event("FLARE", {"x": ch.pos.x, "y": ch.pos.y, "color": "#FF4CD2", "radius": 32, "rays": 6},
                           floor_id=hero.floor_id)
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        return True


@register_spell
class Radiance(ClericSpell):
    id = "radiance"
    tier = 3
    targeting = "none"
    cast_sound = "BLAST"
    cast_animation = "operate"

    def charge_use(self, hero):
        return RADIANCE_COST

    def can_cast(self, game, hero):
        return get_cleric_subclass_strategy(hero).priest

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        floor = game._get_or_create_floor(hero.floor_id)
        game.add_event("FLASH_SCREEN", {"color": "0x80FFFFFF", "duration": 350}, floor_id=hero.floor_id)
        if floor.view_distance is not None and floor.view_distance < RADIANCE_LIGHT_VIEW_THRESHOLD:
            add_buff(hero.buffs, "light", RADIANCE_LIGHT_DURATION, stack_mode="extend")
        fov = player_fov(game, hero)
        for mob in list(floor.mobs.values()):
            if not mob.is_alive or mob.faction == hero.faction or (mob.pos.x, mob.pos.y) not in fov:
                continue
            if mob.has_buff("illuminated"):
                hurt(game, hero, floor, mob, hero.level + RADIANCE_BONUS_DAMAGE)
            else:
                illuminate(mob)
                add_buff(mob.buffs, "was_illuminated_tracker", 999999.0, stack_mode="extend")
            if mob.is_alive:
                add_buff(mob.buffs, "paralysis", RADIANCE_PARALYSIS, stack_mode="stack")
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        return True


def smite_bonus_damage(attacker: Any, defender: Any) -> int:
    """`Smite.bonusDmg`."""
    lo = SMITE_MIN_BASE + attacker.level // 2
    hi = SMITE_MAX_BASE + attacker.level
    return hi if _undead_or_demonic(defender) else hero_damage(lo, hi, attacker)


@register_spell
class Smite(ClericSpell):
    id = "smite"
    tier = 3
    targeting = "target"

    def charge_use(self, hero):
        return SMITE_COST

    def can_cast(self, game, hero):
        return get_cleric_subclass_strategy(hero).paladin

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        floor = game._get_or_create_floor(hero.floor_id)
        enemy = char_at(game, hero, floor, tx, ty)
        if enemy is None or enemy is hero:
            return refuse(game, hero, NO_TARGET)
        add_buff(hero.buffs, SMITE_TRACKER, 1.0, stack_mode="extend")
        weapon = hero.belongings.attacking_weapon()
        if (not _enemy_of(hero, enemy) or is_charmed_by(hero, enemy) or (tx, ty) not in player_fov(game, hero)
                or not can_attack(game, floor, hero, weapon, enemy, through_allies=True)):
            hero.remove_buff(SMITE_TRACKER)
            return refuse(game, hero, INVALID_ENEMY)
        str_req = getattr(weapon, "strength_requirement", None)
        sure = weapon is None or str_req is None or str_req <= hero.get_effective_strength()
        try:
            hero_attack(game, hero, floor, enemy, weapon, guaranteed_hit=sure)
        finally:
            hero.remove_buff(SMITE_TRACKER)
        if not enemy.is_alive:
            game._finish_kill(hero, enemy, floor, hero.floor_id)
        _spend_swing(game, hero, hero.get_attack_delay())
        self.finish_cast(game, hero, tome)
        return True


@register_spell
class LayOnHands(ClericSpell):
    id = "lay_on_hands"
    tier = 3
    targeting = "target"
    cast_sound = "TELEPORT"

    def can_cast(self, game, hero):
        return _pts(hero, Talent.LAY_ON_HANDS) > 0

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        if tx is None or ty is None:
            return refuse(game, hero)
        if max(abs(tx - hero.pos.x), abs(ty - hero.pos.y)) > 1:
            return refuse(game, hero, INVALID_TARGET)
        floor = game._get_or_create_floor(hero.floor_id)
        ch = char_at(game, hero, floor, tx, ty)
        if ch is None:
            return refuse(game, hero, NO_TARGET)
        self._affect(game, hero, ch)
        ally = life_linked_ally(game, hero)
        if ally is not None:
            if ch is hero:
                self._affect(game, hero, ally)
            elif ally is ch:
                self._affect(game, hero, hero)
        game.spend_hero(hero, 0.0)
        self.finish_cast(game, hero, tome)
        return True

    @staticmethod
    def amount(hero: Player) -> int:
        return LAY_ON_HANDS_BASE + LAY_ON_HANDS_PER_POINT * _pts(hero, Talent.LAY_ON_HANDS)

    def _affect(self, game: Any, hero: Player, ch: Any) -> None:
        total = self.amount(hero)
        cap = LAY_ON_HANDS_SHIELD_CAP_FACTOR * total
        barrier = ch.get_shield("barrier")
        held = barrier.amount if barrier is not None else 0
        if ch is hero:
            inc_barrier(ch, max(0, min(cap - held, total)))
            return
        missing = max_hp_of(ch) - ch.hp
        if missing < total:
            extra = total - missing
            if ch.hp != max_hp_of(ch):
                ch.hp = max_hp_of(ch)
                _heal(game, hero, ch, total - extra)
            if extra > 0:
                extra = max(0, min(cap - held, extra))
                if extra > 0:
                    inc_barrier(ch, extra)
        else:
            ch.hp += total
            _heal(game, hero, ch, total)


def _aura_bearers(game: Any, ch: Any) -> List[Player]:
    """The heroes whose `AuraBuff` covers `ch`: allies within two tiles, or her life-linked ally."""
    floor_id = getattr(ch, "floor_id", None)
    if floor_id is None:
        return []
    bearers = []
    for p in game._players_on_floor(floor_id):
        if not p.is_alive or not p.has_buff(AURA_OF_PROTECTION) or p.faction != ch.faction:
            continue
        near = max(abs(ch.pos.x - p.pos.x), abs(ch.pos.y - p.pos.y)) <= AURA_OF_PROTECTION_DISTANCE
        linked = is_powered_by(ch, p) and ch.has_buff(LIFE_LINK_SPELL_BUFF)
        if ch is p or near or linked:
            bearers.append(p)
    return bearers


def aura_of_protection_reduce(game: Any, ch: Any, dmg: int) -> int:
    """`dmg *= 0.9f - 0.1f * pointsInTalent(AURA_OF_PROTECTION)` (`Char.attack`, `Char.damage`)."""
    bearers = _aura_bearers(game, ch)
    if not bearers:
        return dmg
    pts = max(_pts(p, Talent.AURA_OF_PROTECTION) for p in bearers)
    factor = _f32(_f32(AURA_OF_PROTECTION_REDUCTION_BASE) - _f32(_f32(AURA_OF_PROTECTION_REDUCTION_PER_POINT) * pts))
    return int(_f32(dmg * factor))


def aura_of_protection_glyph_bonus(game: Any, ch: Any) -> float:
    """`Glyph.genericProcChanceMultiplier`: the Aura adds to the power of the armor glyphs that protect `ch`."""
    bearers = _aura_bearers(game, ch)
    if not bearers:
        return 0.0
    pts = max(_pts(p, Talent.AURA_OF_PROTECTION) for p in bearers)
    return AURA_OF_PROTECTION_GLYPH_BASE + AURA_OF_PROTECTION_GLYPH_PER_POINT * pts


def aura_glyph_proc(game: Any, ch: Any, attacker: Any, damage: int, floor_mobs: dict, floor, add_event) -> int:
    """`Armor.proc` for an ally the Aura covers (`Char.defenseProc`): each covering hero's armor glyph procs
    with the ally as the defender."""
    from app.engine.entities.armors.armor_glyphs import apply_glyph_proc
    if ch.has_buff("magic_immune"):
        return damage
    for hero in _aura_bearers(game, ch):
        armor = hero.belongings.armor
        if hero is ch or armor is None or armor.enchantment is None or armor.enchantment.type in ("none", None):
            continue
        damage = apply_glyph_proc(armor.enchantment.type, ch, attacker, armor, damage, floor_mobs,
                                  ch.pos.x, ch.pos.y, floor, add_event=add_event, game=game)
    return max(damage, 0)


def aura_holy_ward_block(game: Any, ch: Any, only: Any = None) -> int:
    """`Armor.proc` for an ally the Aura covers (`Char.defenseProc`): the hero's Holy Ward still blocks for it.
    `only` restricts the blocking to that hero's Aura."""
    from app.engine.entities.armors.armor_glyphs import glyph_proc_chance_multiplier
    from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
    if ch.has_buff("magic_immune"):
        return 0
    multiplier = glyph_proc_chance_multiplier(ch, game)
    block = 0
    for hero in _aura_bearers(game, ch):
        if hero is ch or (only is not None and hero is not only):
            continue
        if hero.belongings.armor is None or not hero.has_buff("holy_ward"):
            continue
        block = max(block, math.floor(get_cleric_subclass_strategy(hero).holy_ward_block * multiplier + 0.5))
    return block


@register_spell
class AuraOfProtection(ClericSpell):
    id = "aura_of_protection"
    tier = 3
    targeting = "none"
    cast_sound = "READ"
    cast_animation = "operate"

    def charge_use(self, hero):
        return AURA_OF_PROTECTION_COST

    def can_cast(self, game, hero):
        return _pts(hero, Talent.AURA_OF_PROTECTION) > 0

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        add_buff(hero.buffs, AURA_OF_PROTECTION, AURA_OF_PROTECTION_DURATION, stack_mode="stack")
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        return True


@register_spell
class WallOfLight(ClericSpell):
    id = "wall_of_light"
    tier = 3
    targeting = "cell"
    cast_sound = "CHARGEUP"
    cast_animation = "zap"

    def charge_use(self, hero):
        return 0.0 if hero_light_wall_volume(hero) > 0 else WALL_OF_LIGHT_COST

    def can_cast(self, game, hero):
        return _pts(hero, Talent.WALL_OF_LIGHT) > 0

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        floor = game._get_or_create_floor(hero.floor_id)
        if light_wall_volume(floor, hero.id) > 0:
            blob_id = clear_light_wall(floor, hero.id)
            game.add_event("BLOB_DEPLETED", {"id": blob_id}, floor_id=hero.floor_id)
            game.add_event("MESSAGE", {"text": WALL_EARLY_END, "color": "info"}, player_id=hero.id)
            game.spend_hero(hero, 0.0)
            return False
        if tx is None or ty is None or (tx, ty) == (hero.pos.x, hero.pos.y):
            return refuse(game, hero, INVALID_TARGET)
        closest = (hero.pos.x, hero.pos.y)
        idx = -1
        for i, (dx, dy) in enumerate(CIRCLE8):
            cell = (hero.pos.x + dx, hero.pos.y + dy)
            if math.hypot(tx - cell[0], ty - cell[1]) < math.hypot(tx - closest[0], ty - closest[1]):
                closest, idx = cell, i
        if idx < 0:
            return refuse(game, hero, INVALID_TARGET)
        solid = floor.flags.solid

        def blocked(i: int) -> bool:
            dx, dy = CIRCLE8[i % 8]
            return bool(solid[hero.pos.y + dy][hero.pos.x + dx])

        if blocked(idx) and blocked(idx + 1) and blocked(idx + 7):
            return refuse(game, hero, INVALID_TARGET)
        self.finish_cast(game, hero, tome)
        (ldx, ldy), (rdx, rdy) = _wall_directions(idx)
        knock = CIRCLE8[idx]
        steps = _pts(hero, Talent.WALL_OF_LIGHT)
        self._place(game, hero, floor, closest, knock)
        left = right = closest
        for _ in range(steps):
            left = self._walk(game, hero, floor, left, (0, ldy), knock)
            if left is None:
                break
            left = self._walk(game, hero, floor, left, (ldx, 0), knock)
            if left is None:
                break
        for _ in range(steps):
            right = self._walk(game, hero, floor, right, (rdx, 0), knock)
            if right is None:
                break
            right = self._walk(game, hero, floor, right, (0, rdy), knock)
            if right is None:
                break
        blob_id = light_wall_id(hero.id)
        if blob_id in floor.blob_areas:
            game.add_event("BLOB_UPDATE", blob_cells_event(blob_id, floor.blob_areas[blob_id]), floor_id=hero.floor_id)
        hero._light_wall = floor.blob_areas.get(blob_id)
        game.spend_hero(hero, 1.0)
        return True

    def _walk(self, game, hero, floor, pos: Cell, step: Cell, knock: Cell) -> Optional[Cell]:
        """One step of the wall's arm; `None` leaves the map (`Level.insideMap`)."""
        if step == (0, 0):
            return pos
        nxt = (pos[0] + step[0], pos[1] + step[1])
        if not (1 <= nxt[0] <= floor.width - 2 and 1 <= nxt[1] <= floor.height - 2):
            return None
        self._place(game, hero, floor, nxt, knock)
        return nxt

    def _place(self, game, hero, floor, cell: Cell, knock: Cell) -> None:
        """`WallOfLight.placeWall`."""
        if floor.flags.solid[cell[1]][cell[0]]:
            return
        seed_light_wall(floor, hero.id, cell, WALL_OF_LIGHT_VOLUME)
        ch = _living_chars_by_cell(game, hero, floor).get(cell)
        if ch is None or not _enemy_of(hero, ch) or ch.faction == "neutral":
            return
        from app.engine.game.throw_char import throw_along
        from app.engine.systems.spd_ballistica import PROJECTILE
        throw_along(game, floor, hero.floor_id, ch, (cell[0] + knock[0], cell[1] + knock[1]), 1, False, False,
                    game.add_event, params=PROJECTILE)
        add_buff(ch.buffs, "paralysis", 1.0, stack_mode="stack")


def _living_chars_by_cell(game: Any, hero: Player, floor: Any) -> Dict[Cell, Any]:
    return chars_at(floor, {p.id: p for p in game._players_on_floor(hero.floor_id)})


def _wall_directions(idx: int) -> Tuple[Cell, Cell]:
    """`WallOfLight`'s (left, right) directions, as (x, y), for the `PathFinder.CIRCLE8` index of the target."""
    return {
        0: ((-1, 1), (1, -1)),
        1: ((-1, 0), (1, 0)),
        2: ((1, 1), (-1, -1)),
        3: ((0, -1), (0, 1)),
        4: ((1, -1), (-1, 1)),
        5: ((1, 0), (-1, 0)),
        6: ((-1, -1), (1, 1)),
        7: ((0, -1), (0, 1)),
    }[idx]


@register_spell
class HolyLance(ClericSpell):
    id = "holy_lance"
    tier = 3
    targeting = "bolt"
    cast_sound = "ZAP"
    cast_animation = "zap"

    def charge_use(self, hero):
        return HOLY_LANCE_COST

    def can_cast(self, game, hero):
        return _pts(hero, Talent.HOLY_LANCE) > 0 and not hero.has_buff(LANCE_COOLDOWN)

    @staticmethod
    def damage_range(hero: Player) -> Tuple[int, int]:
        pts = _pts(hero, Talent.HOLY_LANCE)
        return (HOLY_LANCE_MIN_BASE + HOLY_LANCE_MIN_PER_POINT * pts,
                _round_half_up(HOLY_LANCE_MAX_BASE + HOLY_LANCE_MAX_PER_POINT * pts))

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        if tx is None or ty is None:
            return refuse(game, hero)
        floor = game._get_or_create_floor(hero.floor_id)
        base = char_lookup(game, floor, hero.floor_id)

        def foes_only(x: int, y: int) -> Any:
            ch = base(x, y)
            return ch if ch is hero or (ch is not None and _enemy_of(hero, ch)) else None

        target = char_at(game, hero, floor, tx, ty)
        flags = MAGIC_BOLT if target is not None and target is not hero and not _enemy_of(hero, target) else PROJECTILE
        aim = Ballistica((hero.pos.x, hero.pos.y), (tx, ty), flags, floor, foes_only)
        cx, cy = aim.collision_pos
        enemy = char_at(game, hero, floor, cx, cy)
        if enemy is hero:
            return refuse(game, hero, SELF_TARGET)
        if enemy is not None and not _enemy_of(hero, enemy):
            enemy = None
        game.add_event(
            "RANGED_ATTACK",
            {"source": hero.id, "x": hero.pos.x, "y": hero.pos.y, "target_x": cx if enemy else tx,
             "target_y": cy if enemy else ty, "projectile": "throwing_spike", "crit": False, "grim_proc": False,
             "beam_type": None, "sound": "HIT_MAGIC", "is_wand": True, "is_bow": False, "next_attack_in_ms": None},
            floor_id=hero.floor_id,
        )
        if enemy is not None:
            lo, hi = self.damage_range(hero)
            if _undead_or_demonic(enemy):
                lo = hi
            hurt(game, hero, floor, enemy, hero_damage(lo, hi, hero), projectile="throwing_spike", splash_count=10)
            if enemy.is_alive:
                illuminate(enemy)
        else:
            press_cell(floor, (cx, cy), trampler=hero, game=game)
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        add_buff(hero.buffs, LANCE_COOLDOWN, HOLY_LANCE_COOLDOWN, stack_mode="stack")
        return True


@register_spell
class HallowedGround(ClericSpell):
    id = "hallowed_ground"
    tier = 3
    targeting = "cell"
    cast_sound = "MELD"
    cast_animation = "zap"

    def charge_use(self, hero):
        return HALLOWED_GROUND_COST

    def can_cast(self, game, hero):
        return _pts(hero, Talent.HALLOWED_GROUND) > 0

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        if tx is None or ty is None:
            return refuse(game, hero)
        floor = game._get_or_create_floor(hero.floor_id)
        in_map = 0 <= tx < floor.width and 0 <= ty < floor.height
        if not in_map or floor.flags.solid[ty][tx] or (tx, ty) not in player_fov(game, hero):
            return refuse(game, hero, INVALID_TARGET)
        cells = _reach(floor, (tx, ty), _pts(hero, Talent.HALLOWED_GROUND))
        chars = _living_chars_by_cell(game, hero, floor)
        affected: List[Any] = []
        patches: List[dict] = []
        for cell in sorted(cells):
            x, y = cell
            if floor.grid[y][x] in (TileType.FLOOR, TileType.EMBERS, TileType.EMPTY_DECO):
                floor.grid[y][x] = TileType.FLOOR_GRASS
                patches.append({"x": x, "y": y, "tile": TileType.FLOOR_GRASS})
            seed_hallowed(floor, hero.id, cell, HALLOWED_GROUND_VOLUME)
            if cell in chars:
                affected.append(chars[cell])
        if patches:
            floor.rebuild_flags()
            game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=hero.floor_id)
        blob_id = hallowed_id(hero.id)
        game.add_event("BLOB_UPDATE", blob_cells_event(blob_id, floor.blob_areas[blob_id]), floor_id=hero.floor_id)
        for ch in life_linked_pair(floor, hero, affected):
            for event in hallowed_effect(ch, hero, cast=True):
                game.add_event(event["type"], event["data"], floor_id=hero.floor_id)
        game.spend_hero(hero, 1.0)
        self.finish_cast(game, hero, tome)
        return True


def _reach(floor: Any, origin: Cell, radius: int) -> Set[Cell]:
    """`PathFinder.buildDistanceMap(origin, !solid, radius)`: the cells within `radius` steps."""
    solid = floor.flags.solid
    seen = {origin: 0}
    queue = deque([origin])
    while queue:
        cell = queue.popleft()
        if seen[cell] >= radius:
            continue
        for dx, dy in NEIGHBOURS8:
            nxt = (cell[0] + dx, cell[1] + dy)
            if nxt in seen or not (0 <= nxt[0] < floor.width and 0 <= nxt[1] < floor.height):
                continue
            if solid[nxt[1]][nxt[0]]:
                continue
            seen[nxt] = seen[cell] + 1
            queue.append(nxt)
    return set(seen)


MNEMONIC_EXCLUDED = frozenset(canonical_buff(k) for k in (
    ASCENDED_FORM_BUFF, "empowered_strike", "spirit_form", "power_of_many", "beaming_ray_boost",
    "life_link", LIFE_LINK_SPELL_BUFF,
))
MNEMONIC_POSITIVE_TIMED = frozenset(canonical_buff(k) for k in (
    "adrenaline", AURA_OF_PROTECTION, "bless", "blob_immunity", "cleanse", "cleave_tracker", "defensive_stance",
    "divine_sense", "endure_tracker", "feather_fall", "foresight", "frost_imbue", "guard_tracker", "haste",
    "holy_ward", "holy_weapon", "invisibility", "levitation", "lightning_charge", "light",
    "liquid_agility_accuracy", "magic_charge", "magic_immune", "magical_sight", "mind_vision", "natures_power",
    "precise_assault_tracker", "recharging", "shield_of_light_tracker", "shadows", "spin_tracker", "stamina",
    "stasis", "sword_dance", "thrown_use_tracker", "used_item_tracker", "wand_use_tracker",
    "artifact_recharge", "fire_imbue", "toxic_imbue", "greater_haste", "well_fed", "challenge_arena",
    "adrenaline_surge", "barkskin", "arcane_armor", "snipers_mark",
))
MNEMONIC_NEGATIVE_TIMED = frozenset(canonical_buff(k) for k in (
    "amok", "aggression", "blindness", "charm", "chill", "cripple", "daze", "degrade", "frost", "hex",
    "paralysis", "roots", "slow", "soul_mark", "terror", "vertigo", "vulnerable", "wayward_buff", "weakness",
    "burning", "corrosion", "dread", "ooze", "poison",
))


def _extend_buff(ch: Any, buff: Any, extension: float, timed: frozenset) -> None:
    if buff.type in timed:
        buff.remaining += extension
        buff.duration = max(buff.duration, buff.remaining)
    elif buff.type == canonical_buff("bleeding"):
        buff.state.level += extension
        buff.level = max(1, round(buff.state.level))
    elif buff.type == canonical_buff("sungrass_health"):
        buff.level += int(extension)
    elif buff.type == canonical_buff("deferred_damage"):
        from app.engine.game.deferred_damage import extend_deferred
        extend_deferred(ch, int(extension))


def _extend_pools(ch: Any, extension: float) -> None:
    """The positive effects the port keeps outside `ch.buffs`: the heal-over-time pools of `Healing` and
    `ElixirOfAquaticRejuvenation.AquaHealing`, shields (`ShieldBuff.delay`) and `Kinetic.ConservedDamage`."""
    done = ch.mnemonic_pools
    if getattr(ch, "heal_left", 0) <= 0:
        done.discard("healing")
    elif "healing" not in done:
        ch.heal_left += int(extension)
        done.add("healing")
    mob_heal = ch.buffs.get("mob_healing")
    if mob_heal is not None and not mob_heal.mnemonic_extended:
        mob_heal.state.left += int(extension)
        mob_heal.mnemonic_extended = True
    if getattr(ch, "aqua_heal_left", 0) <= 0:
        done.discard("aqua")
    elif "aqua" not in done:
        ch.aqua_heal_left += extension
        done.add("aqua")
    if ch.conserved_damage <= 0:
        done.discard("conserved")
    elif "conserved" not in done:
        ch.conserved_ticks -= int(extension * TICKS_PER_TURN)
        done.add("conserved")
    for shield in ch.shields:
        if not shield.mnemonic_extended:
            shield.delay += extension
            shield.mnemonic_extended = True


def _mnemonic_ally(ch: Any, extension: float) -> None:
    _extend_pools(ch, extension)
    for buff in list(ch.buffs):
        icon = buff_type(buff.type).icon
        if (icon is None or icon.kind != "positive" or buff.mnemonic_extended
                or buff.type in MNEMONIC_EXCLUDED):
            continue
        _extend_buff(ch, buff, extension, MNEMONIC_POSITIVE_TIMED)
        buff.mnemonic_extended = True


def _mnemonic_enemy(ch: Any, extension: float) -> None:
    illuminate(ch)
    for buff in list(ch.buffs):
        if not buff_type(buff.type).negative or buff.mnemonic_extended:
            continue
        _extend_buff(ch, buff, extension, MNEMONIC_NEGATIVE_TIMED)
        buff.mnemonic_extended = True


@register_spell
class MnemonicPrayer(ClericSpell):
    id = "mnemonic_prayer"
    tier = 3
    targeting = "target"

    def charge_use(self, hero):
        return MNEMONIC_PRAYER_COST

    def can_cast(self, game, hero):
        return _pts(hero, Talent.MNEMONIC_PRAYER) > 0

    def on_cast(self, game, hero, tome, tx, ty, item_id=None):
        floor = game._get_or_create_floor(hero.floor_id)
        ch = char_at(game, hero, floor, tx, ty)
        if ch is None or (tx, ty) not in player_fov(game, hero):
            return refuse(game, hero, NO_TARGET)
        extension = float(MNEMONIC_PRAYER_BASE + _pts(hero, Talent.MNEMONIC_PRAYER))
        self._affect(game, hero, ch, extension)
        ally = life_linked_ally(game, hero)
        if ally is not None:
            if ch is hero:
                self._affect(game, hero, ally, extension)
            elif ch is ally:
                self._affect(game, hero, hero, extension)
        game.spend_hero(hero, 0.0)
        self.finish_cast(game, hero, tome)
        return True

    @staticmethod
    def _affect(game: Any, hero: Player, ch: Any, extension: float) -> None:
        if ch is hero or ch.faction == hero.faction:
            _mnemonic_ally(ch, extension)
            sound = "CHARGEUP"
        else:
            _mnemonic_enemy(ch, extension)
            sound = "DEBUFF"
        game.add_event("PLAY_SOUND", {"sound": sound, "x": ch.pos.x, "y": ch.pos.y}, floor_id=hero.floor_id)
