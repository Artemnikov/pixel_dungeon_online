# Copyright (C) 2026 ArtemNikov
#
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import factions_hostile, is_immune, normal_int_range
from app.engine.entities.buffs import add_buff, fold_buffs, remove_buff
from app.engine.game.constants import (
    BLINDNESS_DURATION, BLOCKING_SHIELD_PRIORITY, BLOCKING_SHIELD_TURNS, BURNING_DURATION, CHARM_DURATION, EXPLOSIVE_CURSE_DURABILITY,
    EXPLOSIVE_CURSE_HOT_DURABILITY, EXPLOSIVE_CURSE_WARM_DURABILITY, EXPLOSIVE_CURSE_WEAPON_DAMAGE,
    WAYWARD_DURATION,
)

if TYPE_CHECKING:
    from app.engine.entities.base import Entity
    from app.engine.entities.items.equip import KindOfWeapon


# ---------------------------------------------------------------------------
# Registries
# ---------------------------------------------------------------------------

ENCHANT_RARITY: Dict[str, float] = {
    # common (12.5% each)
    "blazing": 12.5,
    "chilling": 12.5,
    "kinetic": 12.5,
    "shocking": 12.5,
    # uncommon (6.67% each)
    "blocking": 100.0 / 15.0,
    "blooming": 100.0 / 15.0,
    "elastic": 100.0 / 15.0,
    "lucky": 100.0 / 15.0,
    "projecting": 100.0 / 15.0,
    "unstable": 100.0 / 15.0,
    # rare (3.33% each)
    "corrupting": 10.0 / 3.0,
    "grim": 10.0 / 3.0,
    "vampiric": 10.0 / 3.0,
}

ENCHANTS: Tuple[str, ...] = tuple(ENCHANT_RARITY)

CURSES: Tuple[str, ...] = (
    "annoying", "displacing", "dazzling", "explosive",
    "friendly", "polarized", "sacrificial", "wayward",
)

# `Unstable.randomEnchants`: Projecting has no on-hit effect, curses are not included.
_UNSTABLE_POOL: Tuple[str, ...] = (
    "blazing", "blocking", "blooming", "chilling", "kinetic", "corrupting",
    "elastic", "grim", "lucky", "shocking", "vampiric",
)


# ---------------------------------------------------------------------------
# Proc-chance formulas (`items/weapon/enchantments/*.java`, before `procChanceMultiplier`)
# ---------------------------------------------------------------------------

def missing_hp_pct(entity: "Entity") -> float:
    return 1.0 - entity.hp / max(_total_max_hp(entity), 1)


def _proc_chance_blazing_chilling(lvl: int) -> float:
    return (lvl + 1) / (lvl + 3)


def _proc_chance_blooming(lvl: int) -> float:
    return (lvl + 1) / (lvl + 3)


def _proc_chance_corrupting(lvl: int) -> float:
    return (lvl + 5) / (lvl + 25)


def _proc_chance_lucky(lvl: int) -> float:
    return (lvl + 4) / (lvl + 40)


def vampiric_chance(missing_pct: float) -> float:
    return 0.05 + 0.25 * missing_pct


def blocking_chance(lvl: int) -> float:
    return (lvl + 4) / (lvl + 40)


def elastic_chance(lvl: int) -> float:
    return (lvl + 1) / (lvl + 5)


def grim_chance(lvl: int) -> float:
    return 0.5 + 0.05 * lvl


SHOCKING_CHANCE = 1.0 / 3.0

CURSE_PROC_CHANCE: Dict[str, float] = {
    "polarized": 0.5,
    "sacrificial": 0.1,
    "displacing": 1.0 / 12.0,
    "annoying": 0.05,
    "dazzling": 0.1,
    "wayward": 0.25,
    "friendly": 0.1,
}


# ---------------------------------------------------------------------------
# Random generation
# ---------------------------------------------------------------------------

def roll_weapon_level(rng: random.Random = random) -> int:
    r = rng.random()
    if r < 0.75:
        return 0
    if r < 0.95:
        return 1
    return 2


def roll_weapon_enchant(rng: random.Random = random,
                        enchant_mult: float = 1.0,
                        curse_mult: float = 1.0) -> Tuple[Optional[str], bool]:
    r = rng.random()
    curse_threshold = 0.30 * curse_mult
    if r < curse_threshold:
        return rng.choice(CURSES), True
    enchant_threshold = curse_threshold + 0.10 * enchant_mult
    if r < enchant_threshold:
        roll = rng.random() * 100.0
        acc = 0.0
        for name, weight in ENCHANT_RARITY.items():
            acc += weight
            if roll < acc:
                return name, False
        return None, False
    return None, False


def apply_random_enchant_or_glyph(target_item) -> None:
    """Rolls and applies a random weapon enchant or armor glyph to
    target_item in place (no-op for any other item type). Shared by
    ScrollOfEnchantment and the enchant/augment runestones."""
    from app.engine.entities.items.equip import Armor, KindOfWeapon
    if isinstance(target_item, KindOfWeapon):
        ench_name, _ = roll_weapon_enchant(random, enchant_mult=1.0, curse_mult=0.0)
        if ench_name:
            target_item.enchantment = ench_name
    elif isinstance(target_item, Armor):
        from app.engine.entities.armors.armor_glyphs import roll_armor_glyph
        glyph_name, _ = roll_armor_glyph(random, glyph_mult=1.0, curse_mult=0.0)
        if glyph_name:
            target_item.enchantment.type = glyph_name



# ---------------------------------------------------------------------------
# Proc plumbing
# ---------------------------------------------------------------------------

@dataclass
class ProcContext:
    """What `Weapon.Enchantment.proc` reaches for besides the attacker, defender and damage."""

    floor_mobs: dict
    tile_x: int
    tile_y: int
    floor: Any = None
    add_event: Optional[Callable] = None
    game: Any = None
    kinetic_used: Optional[int] = None

    def emit(self, event_type: str, data: dict) -> None:
        if self.add_event is not None:
            self.add_event(event_type, data)
        elif self.game is not None:
            self.game.add_event(event_type, data, floor_id=getattr(self.floor, "floor_id", None))


def _is_hostile(a: "Entity", b: "Entity") -> bool:
    return a.faction != b.faction


def _total_max_hp(entity: "Entity") -> int:
    return entity.get_total_max_hp() if hasattr(entity, "get_total_max_hp") else entity.max_hp


def _arcana_mult(attacker: "Entity") -> float:
    if hasattr(attacker, "belongings"):
        from app.engine.entities.rings import arcana_multiplier
        return arcana_multiplier(attacker)
    return 1.0


def generic_proc_chance_multiplier(attacker: "Entity") -> float:
    """`Enchantment.genericProcChanceMultiplier`: Ring of Arcana plus every buff that boosts a proc."""
    return fold_buffs(attacker, "enchant_factor", _arcana_mult(attacker))


def _chars_on_floor(ctx: ProcContext, extra: Tuple["Entity", ...] = ()) -> List["Entity"]:
    """`Actor.chars()`: the mobs and, when the game is known, the players of the floor."""
    chars = [m for m in (ctx.floor_mobs or {}).values() if m.is_alive]
    seen = {c.id for c in chars}
    if ctx.game is not None:
        floor_id = getattr(ctx.floor, "floor_id", None)
        for p in ctx.game._players_on_floor(floor_id) if floor_id is not None else ():
            if p.is_alive and p.id not in seen:
                chars.append(p)
                seen.add(p.id)
    for ch in extra:
        if ch.is_alive and ch.id not in seen:
            chars.append(ch)
            seen.add(ch.id)
    return chars


def _char_lookup(ctx: ProcContext):
    """`Actor.findChar` for a `Ballistica`: the live mobs of the floor and, when known, its players."""
    occupied = {(c.pos.x, c.pos.y): c for c in _chars_on_floor(ctx)}
    return lambda x, y: occupied.get((x, y))


def _scaling_depth(ctx: ProcContext, entity: "Entity") -> int:
    if ctx.game is not None:
        return ctx.game.scaling_depth(getattr(entity, "floor_id", 1))
    return getattr(ctx.floor, "depth", 1)


def _fiery(entity: "Entity") -> bool:
    return "FIERY" in (getattr(entity, "properties", None) or ()) or is_immune(entity, "blazing")


def _hurt_by_enchant(target: "Entity", amount: float, resisted: bool = False) -> int:
    """`Char.damage(dmg, enchantment)`: enchantment sources are in `AntiMagic.RESISTS`; a resistant target takes half."""
    dmg = math.floor(amount * (0.5 if resisted else 1.0) + 0.5)
    return target.take_magic_damage(dmg) if dmg > 0 else 0


# ---------------------------------------------------------------------------
# Enchantments (`items/weapon/enchantments/*.java`): each takes the weapon, the
# attacker, the defender and the damage about to be dealt, and returns the damage
# ---------------------------------------------------------------------------

def _proc_blazing(weapon, attacker, defender, damage, ctx):
    lvl = max(0, weapon.buffed_lvl())
    chance = _proc_chance_blazing_chilling(lvl) * generic_proc_chance_multiplier(attacker)
    if random.random() < chance:
        power = max(1.0, chance)
        if not defender.has_buff("burning"):
            add_buff(defender.buffs, "burning", duration=BURNING_DURATION, level=1, stack_mode="extend")
            from app.engine.game.dot_death import tag_dot_source
            tag_dot_source(defender, attacker.id, "burning")
            power -= 1
        if power > 0:
            burn = normal_int_range(1, 3 + _scaling_depth(ctx, defender) // 4)
            burn = math.floor(burn * 0.67 * power + 0.5)
            if burn > 0 and not _fiery(defender):
                _hurt_by_enchant(defender, burn)
    return damage


def _proc_chilling(weapon, attacker, defender, damage, ctx):
    lvl = max(0, weapon.buffed_lvl())
    chance = (lvl + 1) / (lvl + 4) * generic_proc_chance_multiplier(attacker)
    if random.random() < chance:
        power = max(1.0, chance)
        to_add = 3.0 * power
        existing = defender.get_buff("chill")
        current = existing.remaining if existing is not None else 0.0
        if existing is not None:
            to_add = min(to_add, 6.0 * power - current)
        if to_add > 0:
            add_buff(defender.buffs, "chill", duration=current + to_add, level=1, stack_mode="extend")
    return damage


_GRASSABLE = (TileType.FLOOR, TileType.EMPTY_DECO, TileType.EMBERS, TileType.FLOOR_GRASS, TileType.FURROWED_GRASS)
_NEIGHBOURS8 = [(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]


def _plant_grass(ctx: ProcContext, attacker: "Entity", x: int, y: int) -> bool:
    """`Blooming.plantGrass`: high grass (furrowed once regeneration is off) on bare, grassy or ember cells without a plant."""
    floor = ctx.floor
    if not (0 <= x < floor.width and 0 <= y < floor.height):
        return False
    if floor.grid[y][x] not in _GRASSABLE or (floor.plants and (x, y) in floor.plants):
        return False
    from app.engine.game.locked_floor import regen_on
    floor.grid[y][x] = TileType.HIGH_GRASS if regen_on(attacker) else TileType.FURROWED_GRASS
    return True


def _proc_blooming(weapon, attacker, defender, damage, ctx):
    lvl = max(0, weapon.buffed_lvl())
    chance = _proc_chance_blooming(lvl) * generic_proc_chance_multiplier(attacker)
    if ctx.floor is None or random.random() >= chance:
        return damage
    power = max(1.0, chance)
    plants = (1.0 + 0.1 * lvl) * power
    plants = math.ceil(plants) if random.random() < plants % 1 else math.floor(plants)
    planted: List[Tuple[int, int]] = []

    def plant(x: int, y: int) -> bool:
        nonlocal plants
        if _plant_grass(ctx, attacker, x, y):
            planted.append((x, y))
            plants -= 1
        return plants <= 0

    done = plant(defender.pos.x, defender.pos.y)
    if not done:
        attacker_cell = (attacker.pos.x, attacker.pos.y)
        cells = [(defender.pos.x + dx, defender.pos.y + dy) for dx, dy in _NEIGHBOURS8
                 if (defender.pos.x + dx, defender.pos.y + dy) != attacker_cell]
        random.shuffle(cells)
        if max(abs(attacker.pos.x - defender.pos.x), abs(attacker.pos.y - defender.pos.y)) <= 1:
            cells.append(attacker_cell)
        for x, y in cells:
            if plant(x, y):
                break
    if planted:
        floor = ctx.floor
        floor.rebuild_flags()
        if ctx.game is not None:
            ctx.game._invalidate_fov_cache()
        ctx.emit("MAP_PATCH", {"tiles": [{"x": x, "y": y, "tile": floor.grid[y][x]} for x, y in planted]})
        ctx.emit("BLOOMING_PROC", {"source": attacker.id, "defender": defender.id,
                                   "cells": [list(c) for c in planted]})
    return damage


def _proc_corrupting(weapon, attacker, defender, damage, ctx):
    lvl = max(0, weapon.buffed_lvl())
    chance = _proc_chance_corrupting(lvl) * generic_proc_chance_multiplier(attacker)
    from app.engine.entities.player import Mob
    props = getattr(defender, "properties", None) or ()
    if not (damage >= defender.hp and random.random() < chance and defender.is_alive
            and isinstance(defender, Mob) and not is_immune(defender, "corruption")
            and "BOSS" not in props and "MINIBOSS" not in props and not defender.has_buff("corruption")):
        return damage
    from app.engine.game.cleanse import negative_buff_types
    defender.hp = _total_max_hp(defender)
    defender.cleanse([b.type for b in defender.buffs if b.type in negative_buff_types() and b.type != "soul_mark"])
    defender.faction = attacker.faction
    add_buff(defender.buffs, "corruption", duration=999.0, level=1)
    owner = attacker if hasattr(attacker, "belongings") else (
        ctx.game.players.get(getattr(attacker, "owner_id", None)) if ctx.game is not None else None)
    if owner is not None and ctx.game is not None and hasattr(ctx.game, "ally_converted"):
        ctx.game.ally_converted(owner, defender)
    power = max(1.0, chance)
    if power > 1.1:
        add_buff(defender.buffs, "adrenaline", duration=float(math.floor(5 * (power - 1) + 0.5)), level=1,
                 stack_mode="extend")
    ctx.emit("CORRUPT_PROC", {"source": attacker.id, "target": defender.id})
    return 0


def _proc_lucky(weapon, attacker, defender, damage, ctx):
    lvl = max(0, weapon.buffed_lvl())
    chance = _proc_chance_lucky(lvl) * generic_proc_chance_multiplier(attacker)
    if random.random() < chance:
        power = max(1.0, chance)
        add_buff(defender.buffs, "luck_proc", duration=2.0, level=-10 + math.floor(5 * power + 0.5),
                 source_id=attacker.id)
    else:
        remove_buff(defender.buffs, "luck_proc")
    return damage


def _proc_vampiric(weapon, attacker, defender, damage, ctx):
    ht = _total_max_hp(attacker)
    chance = vampiric_chance((ht - attacker.hp) / ht) * generic_proc_chance_multiplier(attacker)
    if random.random() < chance and factions_hostile(attacker.faction, defender.faction):
        power = max(1.0, chance)
        heal = min(math.floor(damage * 0.5 * power + 0.5), ht - attacker.hp)
        if heal > 0 and attacker.is_alive:
            attacker.hp += heal
            ctx.emit("VAMPIRIC_PROC", {"source": attacker.id, "heal": heal})
    return damage


def _proc_blocking(weapon, attacker, defender, damage, ctx):
    lvl = max(0, weapon.buffed_lvl())
    chance = blocking_chance(lvl) * generic_proc_chance_multiplier(attacker)
    if random.random() < chance:
        shield = math.floor(max(1.0, chance) * (2 + weapon.buffed_lvl()) + 0.5)
        block = attacker.get_shield("block") or attacker.set_shield("block", 0, priority=BLOCKING_SHIELD_PRIORITY, decay=0)
        block.amount = max(block.amount, shield)
        block.left = BLOCKING_SHIELD_TURNS
        ctx.emit("BLOCKING_PROC", {"source": attacker.id, "shield": shield})
    return damage


def _proc_elastic(weapon, attacker, defender, damage, ctx):
    lvl = max(0, weapon.buffed_lvl())
    chance = elastic_chance(lvl) * generic_proc_chance_multiplier(attacker)
    if random.random() >= chance or ctx.floor is None:
        return damage
    from app.engine.entities.items.equip import MissileWeapon
    from app.engine.game.throw_char import throw_char
    from app.engine.systems.spd_ballistica import PROJECTILE, STOP_TARGET, Ballistica
    floor = ctx.floor
    char_at = _char_lookup(ctx)
    to_target = Ballistica((attacker.pos.x, attacker.pos.y), (defender.pos.x, defender.pos.y), STOP_TARGET,
                           floor, char_at)
    trajectory = Ballistica(to_target.collision_pos, to_target.path[-1], PROJECTILE, floor, char_at)
    start = (defender.pos.x, defender.pos.y)
    add_event = ctx.add_event or (ctx.game.add_event if ctx.game is not None else None)
    throw_char(ctx.game, floor, getattr(attacker, "floor_id", 0), defender, trajectory,
               math.floor(2 * max(1.0, chance) + 0.5), not isinstance(weapon, MissileWeapon), True, add_event)
    end = (defender.pos.x, defender.pos.y)
    if end != start:
        ctx.emit("ELASTIC_PROC", {"target": defender.id, "from_x": start[0], "from_y": start[1],
                                  "to_x": end[0], "to_y": end[1]})
    return damage


def _proc_shocking(weapon, attacker, defender, damage, ctx):
    chance = SHOCKING_CHANCE * generic_proc_chance_multiplier(attacker)
    if random.random() >= chance or ctx.floor is None:
        return damage
    power = max(1.0, chance)
    flags = ctx.floor.flags
    chars = _chars_on_floor(ctx, (defender,))
    affected: List["Entity"] = []

    def reach(origin: Tuple[int, int], dist: int) -> set:
        seen = {origin}
        frontier = [origin]
        for _ in range(dist):
            nxt = []
            for cx, cy in frontier:
                for dx, dy in _NEIGHBOURS8:
                    c = (cx + dx, cy + dy)
                    if (c not in seen and 0 <= c[0] < ctx.floor.width and 0 <= c[1] < ctx.floor.height
                            and not flags.solid[c[1]][c[0]]):
                        seen.add(c)
                        nxt.append(c)
            frontier = nxt
        return seen

    def arc(source: "Entity", dist: int) -> None:
        cells = reach((source.pos.x, source.pos.y), dist)
        hit = [c for c in chars if c is not attacker and c not in affected and (c.pos.x, c.pos.y) in cells]
        affected.extend(hit)
        for ch in hit:
            wet = (ctx.floor.grid[ch.pos.y][ch.pos.x] == TileType.FLOOR_WATER and not getattr(ch, "flying", False))
            arc(ch, 2 if wet else 1)

    arc(defender, 2)
    chain = []
    for ch in affected:
        if ch is defender or not _is_hostile(attacker, ch):
            continue
        electric = "ELECTRIC" in (getattr(ch, "properties", None) or ())
        _hurt_by_enchant(ch, damage * 0.5 * power, resisted=electric)
        chain.append({"id": ch.id, "x": ch.pos.x, "y": ch.pos.y})
    if chain:
        ctx.emit("SHOCKING_PROC", {"source": attacker.id, "defender": defender.id, "defender_x": defender.pos.x,
                                   "defender_y": defender.pos.y, "chain_targets": chain})
    return damage


def _conserved_bonus(attacker: "Entity") -> int:
    """`Kinetic.ConservedDamage.damageBonus`, spent by the proc that reads it."""
    bonus = math.ceil(attacker.conserved_damage)
    attacker.conserved_damage = 0.0
    return bonus


def _proc_kinetic(weapon, attacker, defender, damage, ctx):
    conserved = _conserved_bonus(attacker)
    ctx.kinetic_used = conserved
    return damage + conserved


def _proc_grim(weapon, attacker, defender, damage, ctx):
    """`Grim.proc`: the kill is decided once the true damage is known (`deal_attack_damage`)."""
    defender.grim_max_chance = grim_chance(max(0, weapon.buffed_lvl())) * generic_proc_chance_multiplier(attacker)
    return damage


def _proc_unstable(weapon, attacker, defender, damage, ctx):
    conserved = _conserved_bonus(attacker)
    damage = _PROC_HANDLERS[random.choice(_UNSTABLE_POOL)](weapon, attacker, defender, damage, ctx)
    return damage + conserved


# --- curses (`items/weapon/curses/*.java`) ---

def _proc_polarized(weapon, attacker, defender, damage, ctx):
    if random.random() < CURSE_PROC_CHANCE["polarized"] * generic_proc_chance_multiplier(attacker):
        return math.floor(1.5 * damage + 0.5)
    return 0


def _proc_sacrificial(weapon, attacker, defender, damage, ctx):
    if random.random() < CURSE_PROC_CHANCE["sacrificial"] * generic_proc_chance_multiplier(attacker):
        ht = _total_max_hp(attacker)
        bleed = (attacker.hp / ht) ** 2 * ht / 8
        if random.random() < bleed:
            from app.engine.game.bleeding import apply_bleeding
            apply_bleeding(attacker, max(1.0, bleed))
    return damage


def _proc_displacing(weapon, attacker, defender, damage, ctx):
    if (random.random() < CURSE_PROC_CHANCE["displacing"] * generic_proc_chance_multiplier(attacker)
            and "IMMOVABLE" not in (getattr(defender, "properties", None) or ())
            and ctx.game is not None and ctx.floor is not None):
        from app.engine.game.world import _teleport_char_generic
        _teleport_char_generic(ctx.game, ctx.floor, getattr(defender, "floor_id", attacker.floor_id), defender)
    return damage


def _proc_annoying(weapon, attacker, defender, damage, ctx):
    if random.random() < CURSE_PROC_CHANCE["annoying"] * generic_proc_chance_multiplier(attacker):
        if ctx.game is not None:
            from app.engine.game.ai_spd_common import beckon
            for mob in list((ctx.floor_mobs or {}).values()):
                if mob.is_alive and hasattr(mob, "ai_state"):
                    beckon(ctx.game, mob, (attacker.pos.x, attacker.pos.y))
        from app.engine.game.buff_types.rogue import dispel_invisibility
        dispel_invisibility(attacker)
    return damage


def _proc_dazzling(weapon, attacker, defender, damage, ctx):
    if random.random() < CURSE_PROC_CHANCE["dazzling"] * generic_proc_chance_multiplier(attacker):
        cell = (defender.pos.x, defender.pos.y)
        for ch in _chars_on_floor(ctx, (attacker, defender)):
            sees = ch is defender or ch is attacker or (
                ctx.game is not None and ctx.game._is_in_los(ch.pos, defender.pos, floor_id=getattr(ch, "floor_id", None))
                and max(abs(ch.pos.x - cell[0]), abs(ch.pos.y - cell[1])) <= (
                    ch.get_view_distance() if hasattr(ch, "get_view_distance") else getattr(ch, "view_distance", 8)))
            if sees:
                add_buff(ch.buffs, "blindness", duration=BLINDNESS_DURATION if ch is attacker else BLINDNESS_DURATION / 2,
                         level=1, stack_mode="extend")
    return damage


def _proc_wayward(weapon, attacker, defender, damage, ctx):
    if attacker.has_buff("wayward_buff"):
        remove_buff(attacker.buffs, "wayward_buff")
    elif random.random() < CURSE_PROC_CHANCE["wayward"] * generic_proc_chance_multiplier(attacker):
        add_buff(attacker.buffs, "wayward_buff", duration=WAYWARD_DURATION, level=1, stack_mode="extend")
    return damage


def _proc_friendly(weapon, attacker, defender, damage, ctx):
    from app.engine.game.charm import apply_charm, is_charmed_by
    if is_charmed_by(attacker, defender):
        damage = 0
    if random.random() < CURSE_PROC_CHANCE["friendly"] * generic_proc_chance_multiplier(attacker):
        apply_charm(attacker, defender.id, CHARM_DURATION)
        apply_charm(defender, attacker.id, CHARM_DURATION / 2, ignore_next_hit=True)
        ctx.emit("CHARM_PROC", {"source": attacker.id, "target": defender.id})
    return damage


def _proc_explosive(weapon, attacker, defender, damage, ctx):
    """`Explosive.proc`: the durability lives on the weapon (on the stack a thrown weapon came from)."""
    holder = getattr(weapon, "_parent", None)
    if holder is None or holder.enchantment != "explosive":
        holder = weapon
    durability = holder._explosive_durability
    reduce = math.floor(random.randint(0, 10) * generic_proc_chance_multiplier(attacker) + 0.5)
    before = durability
    durability -= reduce
    crossed_warm = before > EXPLOSIVE_CURSE_WARM_DURABILITY >= durability
    crossed_hot = before > EXPLOSIVE_CURSE_HOT_DURABILITY >= durability
    if crossed_warm:
        _explosive_status(attacker, ctx, "warm")
    elif crossed_hot:
        _explosive_status(attacker, ctx, "hot")
    elif durability <= 0:
        _explode(weapon, attacker, defender, ctx)
        durability += EXPLOSIVE_CURSE_DURABILITY
    holder._explosive_durability = durability
    return damage


_EXPLOSIVE_LOG: Dict[str, Tuple[str, str]] = {
    "warm": ("Your weapon is building energy and getting warm...", "warning"),
    "hot": ("Your weapon is hot! It's about to explode!", "negative"),
}


def _explosive_status(attacker, ctx, heat: str) -> None:
    """`Explosive.proc`: the attacker's sprite says "Warm..."/"Hot!" and the log explains (`GLog.w`/`GLog.n`)."""
    ctx.emit("STATUS_TEXT", {"target": attacker.id, "key": f"statusText.explosive_{heat}", "kind": "warning",
                             "x": attacker.pos.x, "y": attacker.pos.y})
    if ctx.game is not None and hasattr(attacker, "belongings"):
        text, color = _EXPLOSIVE_LOG[heat]
        ctx.game.add_event("MESSAGE", {"key": f"log.explosive_desc_{heat}", "text": text, "color": color},
                           player_id=attacker.id)


def _explode(weapon, attacker, defender, ctx) -> None:
    """The cell next to the defender nearest the attacker (the defender's own when boxed in) blows up as a bomb."""
    floor = ctx.floor
    if floor is None or ctx.game is None:
        return
    best, best_dist = None, None
    for dx, dy in _NEIGHBOURS8:
        x, y = defender.pos.x + dx, defender.pos.y + dy
        if 0 <= x < floor.width and 0 <= y < floor.height and not floor.flags.solid[y][x]:
            dist = math.hypot(attacker.pos.x - x, attacker.pos.y - y)
            if best is None or dist < best_dist:
                best, best_dist = (x, y), dist
    x, y = best if best is not None else (defender.pos.x, defender.pos.y)
    from app.engine.entities.base import Position
    from app.engine.entities.items.bombs import Bomb
    ctx.game.explode_bomb(floor, getattr(attacker, "floor_id", 1),
                          Bomb(pos=Position(x=x, y=y), thrower_id=attacker.id))
    ctx.emit("EXPLOSIVE_PROC", {"x": x, "y": y, "radius": 2})
    from app.engine.entities.items.equip import MissileWeapon
    if isinstance(weapon, MissileWeapon) and hasattr(attacker, "belongings"):
        from app.engine.game.missile_weapons import durability_per_use
        weapon.durability = max(weapon.durability - EXPLOSIVE_CURSE_WEAPON_DAMAGE * durability_per_use(
            weapon, attacker, ctx.game), 1.0)


_PROC_HANDLERS: Dict[str, Callable] = {
    "blazing": _proc_blazing,
    "chilling": _proc_chilling,
    "blooming": _proc_blooming,
    "corrupting": _proc_corrupting,
    "lucky": _proc_lucky,
    "vampiric": _proc_vampiric,
    "blocking": _proc_blocking,
    "elastic": _proc_elastic,
    "shocking": _proc_shocking,
    "kinetic": _proc_kinetic,
    "grim": _proc_grim,
    "unstable": _proc_unstable,
    "polarized": _proc_polarized,
    "sacrificial": _proc_sacrificial,
    "displacing": _proc_displacing,
    "annoying": _proc_annoying,
    "dazzling": _proc_dazzling,
    "wayward": _proc_wayward,
    "friendly": _proc_friendly,
    "explosive": _proc_explosive,
}


def apply_enchant_proc(name: str, attacker: "Entity", defender: "Entity", weapon: "KindOfWeapon",
                       damage: int, ctx: ProcContext) -> int:
    """`Weapon.Enchantment.proc`: the damage the hit goes on to deal (Projecting has no on-hit effect)."""
    handler = _PROC_HANDLERS.get(name)
    return damage if handler is None else handler(weapon, attacker, defender, damage, ctx)


def polarized_roll(chance_multiplier: float = 1.0) -> float:
    return 1.5 if random.random() < CURSE_PROC_CHANCE["polarized"] * chance_multiplier else 0.0
