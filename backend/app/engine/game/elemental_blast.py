# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/hero/abilities/mage/ElementalBlast.java`.

The Mage's staff wand decides the blast: a 360 degree cone of radius
`4 + Blast Radius` that damages and applies the wand's own effect to everything
in it. Time and charge follow SPD; the blast resolves at once rather than when
the missile visual lands.
"""
from __future__ import annotations

import math
import random
from typing import Any, ClassVar, Dict, List, Optional, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.buffs import add_buff, remove_buff
from app.engine.entities.items.equip import Staff
from app.engine.entities.player import Player
from app.engine.entities.talent_enum import Talent
from app.engine.game.blobs import seed_fire
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.charm import apply_charm, set_barrier
from app.engine.game.constants import (
    BLINDNESS_DURATION,
    BURNING_DURATION,
    CHARM_DURATION,
    ELEMENTAL_BLAST_AMOK_DURATION,
    ELEMENTAL_BLAST_BARRIER_BASE_CHARS,
    ELEMENTAL_BLAST_BARRIER_PER_CHAR,
    ELEMENTAL_BLAST_BASE_RADIUS,
    ELEMENTAL_BLAST_CORROSION_DAMAGE,
    ELEMENTAL_BLAST_CORROSION_TURNS,
    ELEMENTAL_BLAST_COST,
    ELEMENTAL_BLAST_DAMAGE_FACTORS,
    ELEMENTAL_BLAST_DAMAGE_RANGE,
    ELEMENTAL_BLAST_EARTH_PER_CHAR,
    ELEMENTAL_BLAST_FIRE_SEED,
    ELEMENTAL_BLAST_LIGHT_DURATION,
    ELEMENTAL_BLAST_POWER_PER_LEVEL,
    ELEMENTAL_BLAST_REGROWTH_CHANCE,
    ELEMENTAL_BLAST_TRANSFUSION_HEAL,
    FROST_DURATION,
    PARALYSIS_DURATION,
    RECHARGING_DURATION,
    ROOTS_DURATION,
)
from app.engine.game.corrosion import apply_corrosion
from app.engine.game.dot_death import tag_dot_source
from app.engine.game.mage_ability_base import MageArmorAbility, hero_damage_int_range, pts
from app.engine.mechanics.cone_aoe import ConeAOE
from app.engine.systems.combat import deal_zap_damage
from app.engine.systems.spd_ballistica import IGNORE_SOFT_SOLID, STOP_SOLID, STOP_TARGET, WONT_STOP, Ballistica

NO_STAFF = "You can't use this ability without your staff."
_REGROW_FROM = (TileType.FLOOR, TileType.EMPTY_DECO, TileType.EMBERS,
                TileType.FLOOR_GRASS, TileType.FURROWED_GRASS)


def staff_wand(player: Player):
    staff = next((i for i in player.belongings.all_items() if isinstance(i, Staff)), None)
    return staff.imbued_wand if staff is not None else None


def _aim(player: Player, floor) -> Ballistica:
    """Aim along the cardinal direction with the most room: only matters off the map."""
    x, y = player.pos.x, player.pos.y
    w, h = floor.width, floor.height
    if max(x, w - x) >= max(y, h - y):
        dst = (x - 1, y) if x > w // 2 else (x + 1, y)
    else:
        dst = (x, y - 1) if y > h // 2 else (x, y + 1)
    return Ballistica((x, y), dst, WONT_STOP, floor)


def _projectile_props(kind: str) -> int:
    props = STOP_SOLID | STOP_TARGET
    if kind == "wand_disintegration" or kind == "wand_warding":
        return STOP_TARGET
    if kind == "wand_fireblast":
        return props | IGNORE_SOFT_SOLID
    return props


def _clear_fire(floor, cell: Tuple[int, int]) -> None:
    for blob in floor.blob_areas.values():
        if blob.get("type") == "fire":
            blob.get("cells", set()).discard(cell)
            blob.get("volume", {}).pop(cell, None)


def _electrify(game, floor, player: Player, cell: Tuple[int, int]) -> None:
    blob_id = f"wand_elec_{player.id}"
    blob = floor.blob_areas.get(blob_id)
    if blob is None:
        blob = {"type": "electricity", "cells": set(), "volume": {}, "tick_counter": 0, "origin": cell,
                "owner": player.id}
        floor.blob_areas[blob_id] = blob
    blob["cells"].add(cell)
    blob["volume"][cell] = blob["volume"].get(cell, 0) + 4
    game.add_event("BLOB_UPDATE", {"id": blob_id, "type": "electricity",
                                   "cells": [(c[0], c[1], blob["volume"].get(c, 4)) for c in blob["cells"]],
                                   "x": cell[0], "y": cell[1]}, floor_id=floor.floor_id)


def _reveal_around(game, floor, cell: Tuple[int, int]) -> None:
    patches: List[dict] = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            x, y = cell[0] + dx, cell[1] + dy
            if not (0 <= x < floor.width and 0 <= y < floor.height):
                continue
            if floor.flags.discoverable[y][x]:
                floor.mapped = True
                if (x, y) not in floor.mapped_tiles:
                    floor.mapped_tiles.append((x, y))
            game._reveal_secret_at(floor, x, y, patches, force=True)
    if patches:
        floor.rebuild_flags()
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor.floor_id)


def _cell_effect(game, floor, player: Player, kind: str, cell: Tuple[int, int], multi: float) -> None:
    x, y = cell
    if kind == "wand_lightning":
        if floor.grid[y][x] == TileType.FLOOR_WATER:
            _electrify(game, floor, player, cell)
    elif kind == "wand_fireblast":
        if floor.grid[y][x] == TileType.DOOR:
            floor.grid[y][x] = TileType.OPEN_DOOR
            floor.rebuild_flags()
            game.add_event("MAP_PATCH", {"tiles": [{"x": x, "y": y, "tile": TileType.OPEN_DOOR}]},
                           floor_id=floor.floor_id)
        if floor.flags.flamable[y][x]:
            seed_fire(floor, cell, ELEMENTAL_BLAST_FIRE_SEED)
    elif kind == "wand_frost":
        _clear_fire(floor, cell)
    elif kind == "wand_prismatic_light":
        _reveal_around(game, floor, cell)
    elif kind == "wand_regrowth":
        if random.random() < ELEMENTAL_BLAST_REGROWTH_CHANCE * multi:
            if floor.grid[y][x] in _REGROW_FROM and cell not in floor.plants:
                floor.grid[y][x] = TileType.HIGH_GRASS
                floor.rebuild_flags()
                game.add_event("MAP_PATCH", {"tiles": [{"x": x, "y": y, "tile": TileType.HIGH_GRASS}]},
                               floor_id=floor.floor_id)


def _heal_ward(ward, factor: float) -> None:
    from app.engine.entities.wands.warding import _ward_heal_amount
    tier = getattr(ward, "_ward_tier", 1)
    heal = _ward_heal_amount(tier, factor)
    if tier <= 3:
        ward._total_zaps = max(0, getattr(ward, "_total_zaps", 0) - heal)
    else:
        ward.hp = min(ward.max_hp, ward.hp + heal)


def _transfuse_ally(game, floor, ch, multi: float) -> None:
    healing = java_round(ELEMENTAL_BLAST_TRANSFUSION_HEAL * multi)
    max_hp = ch.get_total_max_hp() if isinstance(ch, Player) else ch.max_hp
    shielding = ch.hp + healing - max_hp
    if shielding > 0:
        healing -= shielding
        set_barrier(ch, shielding)
    ch.hp += healing
    game.add_event("HEAL", {"target": ch.id, "amount": healing}, floor_id=floor.floor_id)


def _damage(game, player: Player, floor, ch, amount: int, projectile: str) -> None:
    dealt = deal_zap_damage(ch, amount)
    game.add_event("DAMAGE", {"target": ch.id, "amount": dealt, "projectile": projectile,
                              "source_x": player.pos.x, "source_y": player.pos.y}, floor_id=floor.floor_id)
    if not ch.is_alive and not isinstance(ch, Player):
        game._finish_kill(player, ch, floor, floor.floor_id)


def _char_effect(game, floor, player: Player, kind: str, ch, multi: float, radius: int, projectile: str) -> int:
    """The wand's effect on one character other than the hero; returns bonus `charsHit`."""
    enemy = ch.faction != player.faction
    alive_enemy = ch.is_alive and enemy
    hit = 0
    if kind == "wand_lightning":
        if alive_enemy:
            add_buff(ch.buffs, "paralysis", duration=multi * PARALYSIS_DURATION / 2, level=1, stack_mode="extend")
    elif kind == "wand_fireblast":
        if alive_enemy:
            add_buff(ch.buffs, "burning", duration=BURNING_DURATION, level=1, stack_mode="extend")
            tag_dot_source(ch, player.id, "burning")
    elif kind == "wand_corrosion":
        if alive_enemy:
            apply_corrosion(ch, ELEMENTAL_BLAST_CORROSION_TURNS, java_round(ELEMENTAL_BLAST_CORROSION_DAMAGE * multi))
            tag_dot_source(ch, player.id, "corrosion")
            hit = 1
    elif kind == "wand_blast_wave":
        if enemy and ch.is_alive:
            from app.engine.game.throw_char import throw_away_wont_stop
            dist = math.hypot(ch.pos.x - player.pos.x, ch.pos.y - player.pos.y)
            knockback = int((radius + 1 - int(dist)) * multi)
            throw_away_wont_stop(game, floor, floor.floor_id, ch, (player.pos.x, player.pos.y), knockback,
                                 True, True, game.add_event)
    elif kind == "wand_frost":
        if alive_enemy:
            add_buff(ch.buffs, "frost", duration=multi * FROST_DURATION, level=1, stack_mode="extend")
    elif kind == "wand_prismatic_light":
        if alive_enemy:
            add_buff(ch.buffs, "blindness", duration=multi * BLINDNESS_DURATION / 2, level=1, stack_mode="extend")
            hit = 1
    elif kind == "wand_warding":
        if getattr(ch, "mob_type", None) == "ward":
            _heal_ward(ch, multi)
            hit = 1
    elif kind == "wand_transfusion":
        if not enemy or ch.has_buff("charm"):
            _transfuse_ally(game, floor, ch, multi)
        elif "UNDEAD" not in (getattr(ch, "properties", None) or []):
            apply_charm(ch, player.id, multi * CHARM_DURATION / 2)
        else:
            _damage(game, player, floor, ch,
                    java_round(hero_damage_int_range(player, *ELEMENTAL_BLAST_DAMAGE_RANGE) * multi), projectile)
        hit = 1
    elif kind == "wand_corruption":
        if alive_enemy:
            add_buff(ch.buffs, "amok", duration=multi * ELEMENTAL_BLAST_AMOK_DURATION, level=1, stack_mode="extend")
            hit = 1
    elif kind == "wand_regrowth":
        if enemy and ch.is_alive:
            add_buff(ch.buffs, "roots", duration=multi * ROOTS_DURATION, level=1, stack_mode="extend")
            hit = 1
    return hit


def _self_effect(game, floor, player: Player, kind: str, multi: float, chars_hit: int) -> None:
    if kind == "wand_magic_missile":
        add_buff(player.buffs, "recharging", duration=multi * RECHARGING_DURATION / 2, level=1, stack_mode="extend")
        game.add_event("SPELL_SPRITE", {"x": player.pos.x, "y": player.pos.y, "index": 2}, floor_id=floor.floor_id)
    elif kind == "wand_living_earth" and chars_hit > 0:
        amount = java_round(multi * chars_hit * ELEMENTAL_BLAST_EARTH_PER_CHAR)
        for mob in floor.mobs.values():
            if mob.is_alive and getattr(mob, "mob_type", None) == "earth_guardian" and mob.faction == player.faction:
                mob.hp = min(mob.max_hp, mob.hp + amount)
                game.add_event("HEAL", {"target": mob.id, "amount": amount}, floor_id=floor.floor_id)
                break
    elif kind == "wand_frost":
        remove_buff(player.buffs, "burning")
    elif kind == "wand_prismatic_light":
        add_buff(player.buffs, "light", duration=multi * ELEMENTAL_BLAST_LIGHT_DURATION, level=1, stack_mode="extend")


class ElementalBlastArmorAbility(MageArmorAbility):
    """35% Charge: blast the area around the Mage with the staff wand's element."""

    base_cost: ClassVar[int] = ELEMENTAL_BLAST_COST

    def can_use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> Tuple[bool, Optional[str]]:
        ok, err = super().can_use(game, player, tx, ty)
        if not ok:
            return ok, err
        if staff_wand(player) is None:
            return False, NO_STAFF
        return True, None

    def perform(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> None:
        wand = staff_wand(player)
        kind = wand.kind
        floor = game._get_or_create_floor(player.floor_id)
        radius = ELEMENTAL_BLAST_BASE_RADIUS + pts(player, Talent.BLAST_RADIUS)
        aim = _aim(player, floor)
        cone = ConeAOE(aim, floor, radius, 360, _projectile_props(kind))
        multi = 1.0 + ELEMENTAL_BLAST_POWER_PER_LEVEL * pts(player, Talent.ELEMENTAL_POWER_TALENT)
        projectile = wand.projectile_type

        game.add_event("ELEMENTAL_BLAST", {
            "player": player.id, "x": player.pos.x, "y": player.pos.y, "projectile": projectile,
            "rays": [list(r.path[r.dist]) for r in cone.outer_rays],
        }, floor_id=player.floor_id, source_player_id=player.id)
        game.add_event("PLAY_SOUND", {"sound": "CHARGEUP"}, floor_id=player.floor_id, source_player_id=player.id)

        chars: Dict[Tuple[int, int], Any] = {}
        for mob in floor.mobs.values():
            if mob.is_alive:
                chars[(mob.pos.x, mob.pos.y)] = mob
        for other in game._players_on_floor(player.floor_id):
            if other.id != player.id and other.is_alive and not other.is_downed:
                chars[(other.pos.x, other.pos.y)] = other

        factor = ELEMENTAL_BLAST_DAMAGE_FACTORS[kind]
        chars_hit = 0
        for cell in sorted(cone.cells, key=lambda c: (c[1], c[0])):
            _cell_effect(game, floor, player, kind, cell, multi)
            ch = chars.get(cell)
            if ch is None or not ch.is_alive:
                continue
            damage = java_round(hero_damage_int_range(player, *ELEMENTAL_BLAST_DAMAGE_RANGE) * multi * factor)
            if damage > 0 and ch.faction != player.faction:
                _damage(game, player, floor, ch, damage, projectile)
                chars_hit += 1
            chars_hit += _char_effect(game, floor, player, kind, ch, multi, radius, projectile)

        _self_effect(game, floor, player, kind, multi, chars_hit)

        barrier_pts = pts(player, Talent.REACTIVE_BARRIER)
        chars_hit = min(ELEMENTAL_BLAST_BARRIER_BASE_CHARS + barrier_pts, chars_hit)
        if chars_hit > 0 and barrier_pts > 0:
            set_barrier(player, java_round(chars_hit * ELEMENTAL_BLAST_BARRIER_PER_CHAR * barrier_pts))
        game._invalidate_fov_cache()
