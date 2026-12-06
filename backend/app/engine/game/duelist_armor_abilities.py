# Copyright (C) 2026 ArtemNikov
#
"""The Duelist's armor abilities: Challenge, Elemental Strike and Feint
(actors/hero/abilities/duelist/*.java) and their talents."""
from __future__ import annotations

import math
import random
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.engine.entities.base import Position, chebyshev_distance, is_immune
from app.engine.entities.buffs import add_buff, has_buff, remove_buff
from app.engine.entities.player import CharacterClass, Mob
from app.engine.entities.talent_enum import ArmorAbilityType, Talent
from app.engine.game.armor_ability_base import ArmorAbilityBase, FractionalChargeMixin
from app.engine.game.boss_targets import player_fov
from app.engine.game.buff_types.duelist import COUNTER_ABILITY_TRACKER
from app.engine.game.buff_types.duelist_armor import (
    AFTERIMAGE_FADE,
    DIRECTED_POWER_TRACKER,
    DUEL_PARTICIPANT,
    ES_FURROW_COUNTER,
    ES_LUCKY_TRACKER,
    FEINT_CONFUSION,
    ELIMINATION_MATCH_TRACKER,
    SPECTATOR_FREEZE,
)
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.constants import (
    CHALLENGE_COST,
    PERMANENT_BUFF_DURATION,
    DIRECTED_POWER_PER_TARGET_POINT,
    DUEL_DISTANCE,
    DUEL_DURATION,
    ELEMENTAL_STRIKE_ANGLE_PER_POINT,
    ELEMENTAL_STRIKE_BASE_ANGLE,
    ELEMENTAL_STRIKE_BASE_RANGE,
    ELEMENTAL_STRIKE_BLOB_VOLUME,
    ELEMENTAL_STRIKE_COST,
    ELEMENTAL_STRIKE_FURROW_CAP,
    ELEMENTAL_STRIKE_FURROW_IDLE_STEP,
    ELEMENTAL_STRIKE_GRASS_CELLS,
    ELEMENTAL_STRIKE_KINETIC_FACTOR,
    ELEMENTAL_STRIKE_LUCKY_CHANCE,
    ELIMINATION_MATCH_COST_FACTOR,
    FEINT_COST,
    FEINT_HASTE_PER_POINT,
    FEINT_VULNERABLE_PER_POINT,
    STRIKING_FORCE_PER_POINT,
)
from app.engine.game.duelist_weapon_skills import (
    NEIGHBOURS8,
    _blocked_by_char,
    _relocate,
    can_attack,
    hero_attack,
)
from app.engine.mechanics.cone_aoe import ConeAOE
from app.engine.systems.spd_ballistica import STOP_SOLID, STOP_TARGET, WONT_STOP, Ballistica, char_lookup

NO_TARGET = "no_target"


def _pts(player, talent: str) -> int:
    return player.talents.points(talent)


class DuelistArmorAbility(FractionalChargeMixin, ArmorAbilityBase):
    required_class = CharacterClass.DUELIST

    def _walkable(self, floor, x: int, y: int) -> bool:
        flags = floor.flags
        return flags is None or flags.passable[y][x] or flags.avoid[y][x]

    def _free_walkable(self, game, floor, player, x: int, y: int) -> bool:
        return self._walkable(floor, x, y) and (
            (x, y) == (player.pos.x, player.pos.y) or not _blocked_by_char(game, floor, player, x, y))


def _distances(floor, start: Tuple[int, int], passable, limit: Optional[int] = None) -> Dict[Tuple[int, int], int]:
    """`PathFinder.buildDistanceMap`: 8-neighbour steps from `start` over cells `passable` accepts."""
    dist = {start: 0}
    frontier = [start]
    step = 0
    while frontier and (limit is None or step < limit):
        step += 1
        nxt = []
        for cx, cy in frontier:
            for dx, dy in NEIGHBOURS8:
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in dist or not (0 <= nx < floor.width and 0 <= ny < floor.height) or not passable(nx, ny):
                    continue
                dist[(nx, ny)] = step
                nxt.append((nx, ny))
        frontier = nxt
    return dist


class ChallengeArmorAbility(DuelistArmorAbility):
    """35% charge: a 10-turn duel with one foe; everyone else is frozen as spectators."""

    base_cost = CHALLENGE_COST

    def get_cost(self, player) -> float:
        cost = super().get_cost(player)
        if has_buff(player.buffs, ELIMINATION_MATCH_TRACKER):
            cost *= ELIMINATION_MATCH_COST_FACTOR ** _pts(player, Talent.ELIMINATION_MATCH)
        return cost

    def can_use(self, game, player, tx, ty):
        ok, err = super().can_use(game, player, tx, ty)
        if not ok:
            return ok, err
        if tx is None or ty is None:
            return False, ""
        floor = game._get_or_create_floor(player.floor_id)
        target = self._target(game, player, floor, tx, ty)
        if target is None:
            return False, NO_TARGET
        if has_buff(player.buffs, DUEL_PARTICIPANT):
            return False, "already_dueling"
        if target.faction == player.faction:
            return False, "ally_target"
        return True, None

    @staticmethod
    def _target(game, player, floor, tx, ty):
        target = game._entity_at(floor, player.floor_id, tx, ty, exclude_id=player.id, active_players_only=True)
        if target is None or (tx, ty) not in player_fov(game, player):
            return None
        return target

    def use(self, game, player, tx, ty) -> bool:
        ok, err = self.can_use(game, player, tx, ty)
        if not ok:
            return self.refuse(game, player, err)
        floor = game._get_or_create_floor(player.floor_id)
        target = self._target(game, player, floor, tx, ty)
        blink = self._blink_cell(game, floor, player, target)
        if blink is None:
            return self.refuse(game, player, "unreachable_target")
        if max(abs(blink[0] - target.pos.x), abs(blink[1] - target.pos.y)) > DUEL_DISTANCE:
            return self.refuse(game, player, "distant_target")
        if blink != (player.pos.x, player.pos.y):
            _relocate(game, player, floor, blink[0], blink[1])
            game.add_event("PLAY_SOUND", {"sound": "PUFF", "rate": 1.0}, floor_id=player.floor_id,
                           source_player_id=player.id)
        self._start_duel(game, player, floor, target)
        self._spend(player)
        from app.engine.game.buff_types.rogue import dispel_invisibility
        dispel_invisibility(player)
        game.spend_hero(player, 0.0)
        remove_buff(player.buffs, ELIMINATION_MATCH_TRACKER)
        game.add_event("CHALLENGE", {"player": player.id, "target": target.id, "turns": DUEL_DURATION},
                       floor_id=player.floor_id, source_player_id=player.id)
        return True

    def perform(self, game, player, tx, ty) -> None:
        """Unused: `use` runs the whole ability."""

    def _blink_cell(self, game, floor, player, target) -> Optional[Tuple[int, int]]:
        """Where the hero ends up: Close the Gap blinks her toward the foe; she must be able to walk to it."""
        origin = (player.pos.x, player.pos.y)
        reachable = _distances(floor, (target.pos.x, target.pos.y),
                               lambda x, y: self._free_walkable(game, floor, player, x, y))
        blink = origin
        points = _pts(player, Talent.CLOSE_THE_GAP)
        if points > 0 and not has_buff(player.buffs, "roots"):
            near = _distances(floor, origin, lambda x, y: self._walkable(floor, x, y), 1 + points)
            for cell in near:
                if cell not in reachable or cell == (target.pos.x, target.pos.y):
                    continue
                if not (floor.flags is None or floor.flags.passable[cell[1]][cell[0]] or (player.flying and floor.flags.avoid[cell[1]][cell[0]])):
                    continue
                d_cell = max(abs(cell[0] - target.pos.x), abs(cell[1] - target.pos.y))
                d_best = max(abs(blink[0] - target.pos.x), abs(blink[1] - target.pos.y))
                if d_cell < d_best or (d_cell == d_best and math.hypot(cell[0] - origin[0], cell[1] - origin[1])
                                       < math.hypot(blink[0] - origin[0], blink[1] - origin[1])):
                    blink = cell
        return blink if blink in reachable else None

    def _start_duel(self, game, player, floor, target) -> None:
        boss_target = "BOSS" in (getattr(target, "properties", None) or ())
        if not boss_target:
            for mob in floor.mobs.values():
                if (mob is not target and mob.is_alive and mob.faction != player.faction
                        and getattr(mob, "type", "") != "npc"):
                    add_buff(mob.buffs, SPECTATOR_FREEZE, float(DUEL_DURATION), stack_mode="extend")
        mark = add_buff(target.buffs, DUEL_PARTICIPANT, float(DUEL_DURATION + 1), stack_mode="extend")
        mark.source_id = player.id
        add_buff(player.buffs, DUEL_PARTICIPANT, float(DUEL_DURATION + 1), stack_mode="extend")
        if hasattr(target, "aggro_target_id"):
            target.aggro_target_id = player.id
            target.ai_state = "hunting"


class ElementalStrikeArmorAbility(DuelistArmorAbility):
    """25% charge: a strike plus a cone of the wielded weapon's enchantment."""

    base_cost = ELEMENTAL_STRIKE_COST

    def can_use(self, game, player, tx, ty):
        ok, err = super().can_use(game, player, tx, ty)
        if ok and (tx is None or ty is None):
            return False, ""
        return ok, err

    def perform(self, game, player, tx, ty) -> None:
        floor = game._get_or_create_floor(player.floor_id)
        reach = _pts(player, Talent.ELEMENTAL_REACH)
        char_at = char_lookup(game, floor, player.floor_id)
        aim = Ballistica((player.pos.x, player.pos.y), (tx, ty), WONT_STOP, floor, char_at)
        dist = min(aim.dist, ELEMENTAL_STRIKE_BASE_RANGE + reach)
        cone = ConeAOE(aim, floor, dist, ELEMENTAL_STRIKE_BASE_ANGLE + ELEMENTAL_STRIKE_ANGLE_PER_POINT * reach,
                       STOP_SOLID | STOP_TARGET, char_at)
        weapon = player.belongings.weapon
        enchant = getattr(weapon, "enchantment", None) if weapon is not None and getattr(weapon, "kind", "") in (
            "melee_weapon", "dagger", "worn_shortsword") else None
        power = 1.0 + STRIKING_FORCE_PER_POINT * _pts(player, Talent.STRIKING_FORCE)
        enemies = self._enemies_in(game, floor, player, cone.cells)
        hit_count = len(enemies)

        directed = _pts(player, Talent.DIRECTED_POWER)
        if directed > 0:
            tracker = add_buff(player.buffs, DIRECTED_POWER_TRACKER, 1.0, stack_mode="extend")
            tracker.state.ench_boost = DIRECTED_POWER_PER_TARGET_POINT * hit_count * directed
        self._before_attack(game, player, enchant, hit_count, power)

        stored_kinetic = player.conserved_damage if enchant == "kinetic" else 0
        primary = game._entity_at(floor, player.floor_id, tx, ty, exclude_id=player.id, active_players_only=True)
        if primary is not None and (primary.faction == player.faction or not can_attack(game, floor, player, weapon, primary)):
            primary = None
        old_pos = (primary.pos.x, primary.pos.y) if primary is not None else None
        if primary is not None:
            hero_attack(game, player, floor, primary, weapon, 1.0, 0)
            if not primary.is_alive:
                game._finish_kill(player, primary, floor, player.floor_id)
        remove_buff(player.buffs, DIRECTED_POWER_TRACKER)

        self._cells(game, floor, player, cone.cells, enchant, power, hit_count)
        affected = self._enemies_in(game, floor, player, cone.cells)
        self._chars(game, player, floor, affected, primary, old_pos, enchant, power, stored_kinetic)

        from app.engine.game.buff_types.rogue import dispel_invisibility
        dispel_invisibility(player)
        game.spend_hero(player, player.get_attack_delay())
        game.add_event("ELEMENTAL_STRIKE", {"player": player.id, "enchant": enchant or "", "hit_count": hit_count},
                       floor_id=player.floor_id, source_player_id=player.id)

    @staticmethod
    def _enemies_in(game, floor, player, cells) -> List[Any]:
        chars = [m for m in floor.mobs.values() if m.is_alive]
        chars += [p for p in game._players_on_floor(player.floor_id) if p is not player and p.is_alive]
        return [c for c in chars if c.faction != player.faction and (c.pos.x, c.pos.y) in cells]

    @staticmethod
    def _before_attack(game, player, enchant, hit_count: int, power: float) -> None:
        """Effects that precede the strike: Blocking shields, Vampiric heals, Sacrificial bleeds the hero."""
        if enchant == "blocking" and hit_count > 0:
            from app.engine.game.charm import set_barrier
            set_barrier(player, java_round(java_round(6.0 * hit_count * power)))
        elif enchant == "vampiric" and hit_count > 0:
            heal = min(java_round(2.5 * hit_count * power), player.get_total_max_hp() - player.hp)
            if heal > 0:
                player.hp += heal
        elif enchant == "sacrificial":
            from app.engine.game.bleeding import apply_bleeding
            apply_bleeding(player, 10 * power)

    @staticmethod
    def _cells(game, floor, player, cells, enchant: Optional[str], power: float, hit_count: int) -> None:
        if enchant == "blooming":
            ElementalStrikeArmorAbility._grow_grass(game, floor, player, cells, power, hit_count)
            return
        blob = {"blazing": "fire", "chilling": "freezing", "shocking": "electricity"}.get(enchant or "")
        if blob is None:
            return
        volume = java_round(ELEMENTAL_STRIKE_BLOB_VOLUME * power)
        area = next((b for b in floor.blob_areas.values() if b.get("type") == blob), None)
        if area is None:
            area = {"type": blob, "cells": set(), "volume": {}}
            floor.blob_areas[f"{blob}_{uuid.uuid4().hex[:8]}"] = area
        for cell in cells:
            if floor.flags is None or not floor.flags.solid[cell[1]][cell[0]]:
                area["cells"].add(cell)
                area["volume"][cell] = area["volume"].get(cell, 0) + volume

    @staticmethod
    def _grow_grass(game, floor, player, cells, power: float, hit_count: int) -> None:
        """Blooming: high grass on up to 8 open cells of the cone, plain grass on the rest; once a hero
        has grown 40 uses' worth (4 per idle use) without gaining experience it is furrowed grass."""
        from app.engine.dungeon.constants import TileType
        from app.engine.game.buff_types.huntress import count_up, counter
        from app.engine.game.locked_floor import regen_on
        grass_type = TileType.HIGH_GRASS
        if counter(player, ES_FURROW_COUNTER) >= ELEMENTAL_STRIKE_FURROW_CAP or not regen_on(player):
            grass_type = TileType.FURROWED_GRASS
        else:
            idle = hit_count == 0 and not any(
                m.is_alive and m.faction != player.faction and (m.pos.x, m.pos.y) in player_fov(game, player)
                for m in floor.mobs.values())
            count_up(player, ES_FURROW_COUNTER, ELEMENTAL_STRIKE_FURROW_IDLE_STEP if idle else 1)
        to_place = java_round(ELEMENTAL_STRIKE_GRASS_CELLS * power)
        open_tiles = (TileType.FLOOR, TileType.EMBERS, TileType.EMPTY_DECO, TileType.FLOOR_GRASS)
        order = list(cells)
        random.shuffle(order)
        patches = []
        for x, y in order:
            if floor.grid[y][x] not in open_tiles:
                continue
            occupant = game._entity_at(floor, player.floor_id, x, y, exclude_id=None)
            immovable = occupant is not None and "IMMOVABLE" in (getattr(occupant, "properties", None) or ())
            if to_place > 0 and not immovable and (floor.plants is None or (x, y) not in floor.plants):
                floor.grid[y][x] = grass_type
                to_place -= 1
            else:
                floor.grid[y][x] = TileType.FLOOR_GRASS
            patches.append({"x": x, "y": y, "tile": floor.grid[y][x]})
        if patches:
            game._invalidate_fov_cache()
            game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=player.floor_id)

    @staticmethod
    def _chars(game, player, floor, affected, primary, old_pos, enchant, power, stored_kinetic: int = 0) -> None:
        """`perCharEffect`: what the enchantment does to every character in the cone."""
        from app.engine.game.throw_char import throw_away_wont_stop

        def hurt(ch, dmg: int) -> None:
            ch.take_damage(max(0, dmg))
            if not ch.is_alive:
                game._finish_kill(player, ch, floor, player.floor_id)

        if enchant == "kinetic" and primary is None:
            player.conserved_damage = 0
        if enchant == "explosive" and affected and random.random() < 0.5 * power:
            from app.engine.entities.items.bombs import Bomb
            exploding = random.choice(affected)
            game.explode_bomb(floor, player.floor_id,
                              Bomb(pos=Position(x=exploding.pos.x, y=exploding.pos.y), thrower_id=player.id))
        if enchant == "elastic":
            affected = sorted(affected, key=lambda c: max(abs(c.pos.x - player.pos.x), abs(c.pos.y - player.pos.y)))
        for ch in affected:
            if not ch.is_alive:
                continue
            if enchant is None:
                hurt(ch, java_round(power * random.randint(6, 12)))
            elif enchant == "kinetic":
                if stored_kinetic > 0 and ch is not primary:
                    hurt(ch, java_round(stored_kinetic * ELEMENTAL_STRIKE_KINETIC_FACTOR * power))
            elif enchant == "lucky":
                if (random.random() < ELEMENTAL_STRIKE_LUCKY_CHANCE * power
                        and not has_buff(ch.buffs, ES_LUCKY_TRACKER)):
                    from app.engine.systems.wealth_drops import lucky_loot
                    item = lucky_loot(player, player.floor_id)
                    item.id = str(uuid.uuid4())
                    item.pos = Position(x=ch.pos.x, y=ch.pos.y)
                    item.dropped_at = time.time()
                    floor.items[item.id] = item
                    add_buff(ch.buffs, ES_LUCKY_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")
            elif enchant == "unstable":
                weapon = player.belongings.weapon
                if ch is not primary and weapon is not None:
                    from app.engine.entities.weapons.weapon_enchants import ProcContext, apply_enchant_proc
                    roll = random.randint(player.get_damage_min(), player.get_damage_max())
                    apply_enchant_proc("unstable", player, ch, weapon, roll,
                                       ProcContext(floor.mobs, ch.pos.x, ch.pos.y, floor, game.add_event, game))
            elif enchant == "corrupting":
                if (ch is not primary and isinstance(ch, Mob) and not has_buff(ch.buffs, "corruption")
                        and not is_immune(ch, "corruption")):
                    missing = 1.0 - ch.hp / max(ch.max_hp, 1)
                    if random.random() < (0.05 + 0.2 * missing) * power:
                        ch.faction = player.faction
                        add_buff(ch.buffs, "corruption", PERMANENT_BUFF_DURATION, level=1)
                        ch.hp = ch.max_hp
                        game.ally_converted(player, ch)
            elif enchant == "displacing":
                if random.random() < 0.5 * power:
                    from app.engine.game.world import _teleport_char_generic
                    _teleport_char_generic(game, floor, player.floor_id, ch)
            elif enchant == "friendly":
                if random.random() < 0.5 * power:
                    from app.engine.game.charm import apply_charm
                    apply_charm(ch, player.id, 6.0)
            elif enchant == "blooming":
                add_buff(ch.buffs, "roots", float(java_round(6.0 * power)), stack_mode="extend")
            elif enchant == "elastic":
                if ch is primary and old_pos != (ch.pos.x, ch.pos.y):
                    continue
                throw_away_wont_stop(game, floor, player.floor_id, ch, (player.pos.x, player.pos.y),
                                     java_round(5 * power), True, True, game.add_event)
            elif enchant == "projecting" and ch is not primary:
                hurt(ch, java_round(random.randint(player.get_damage_min(), player.get_damage_max()) * 0.3 * power))
            elif enchant == "grim" and ch is not primary:
                missing = 1.0 - ch.hp / max(ch.max_hp, 1)
                if random.random() < (0.06 + 0.24 * missing) * power:
                    hurt(ch, ch.hp)
            elif enchant == "annoying":
                if random.random() < 0.2 * power:
                    add_buff(ch.buffs, "amok", 6.0, stack_mode="extend")
            elif enchant == "dazzling":
                if random.random() < 0.5 * power:
                    add_buff(ch.buffs, "blindness", 6.0, stack_mode="extend")
            elif enchant == "sacrificial":
                from app.engine.game.bleeding import apply_bleeding
                apply_bleeding(ch, 12.0 * power)
                from app.engine.game.dot_death import tag_dot_source
                tag_dot_source(ch, player.id, "bleeding")
            elif enchant == "wayward":
                if random.random() < 0.5 * power:
                    add_buff(ch.buffs, "hex", 6.0, stack_mode="extend")
            elif enchant == "polarized":
                if random.random() < 0.5 * power:
                    hurt(ch, random.randint(24, 36))


class FeintArmorAbility(DuelistArmorAbility):
    """50% charge: leap to an adjacent cell, leaving an afterimage that draws enemies' attention."""

    base_cost = FEINT_COST

    def can_use(self, game, player, tx, ty):
        ok, err = super().can_use(game, player, tx, ty)
        if not ok:
            return ok, err
        if tx is None or ty is None:
            return False, ""
        if chebyshev_distance(player.pos.x, player.pos.y, tx, ty) != 1:
            return False, "too_far"
        floor = game._get_or_create_floor(player.floor_id)
        if has_buff(player.buffs, "roots") or not (0 <= tx < floor.width and 0 <= ty < floor.height):
            return False, "bad_location"
        if (floor.flags is not None and floor.flags.solid[ty][tx]) or _blocked_by_char(game, floor, player, tx, ty):
            return False, "bad_location"
        return True, None

    def perform(self, game, player, tx, ty) -> None:
        floor = game._get_or_create_floor(player.floor_id)
        old = (player.pos.x, player.pos.y)
        game.add_event("PLAY_SOUND", {"sound": "MISS", "rate": 1.0}, floor_id=player.floor_id, source_player_id=player.id)
        _relocate(game, player, floor, tx, ty)
        from app.engine.game.buff_types.rogue import dispel_invisibility
        dispel_invisibility(player)
        image = Mob(
            id=f"afterimage_{uuid.uuid4().hex[:8]}", name="Afterimage", type="afterimage",
            pos=Position(x=old[0], y=old[1]), hp=1, max_hp=1, attack=0, defense=0, defense_skill=0,
            dr_min=0, dr_max=0, properties=["INORGANIC", "DECOY", "IMMOVABLE"], faction=player.faction,
        )
        image.owner_id = player.id
        floor.mobs[image.id] = image
        add_buff(image.buffs, AFTERIMAGE_FADE, max(1.0, game.hero_cooldown(player)) + 1.0, stack_mode="extend")
        for mob in floor.mobs.values():
            if not mob.is_alive or mob.faction == player.faction or mob is image:
                continue
            if (getattr(mob, "aggro_target_id", None) == player.id and mob.ai_state == "hunting") or (
                    mob.ai_state not in ("passive",) and chebyshev_distance(mob.pos.x, mob.pos.y, old[0], old[1]) <= 2):
                if hasattr(mob, "aggro_target_id"):
                    mob.aggro_target_id = image.id
                mob.ai_state = "hunting"
        game.spend_hero(player, 1.0)
        game.add_event("FEINT", {"player": player.id, "afterimage": image.id, "x": old[0], "y": old[1]},
                       floor_id=player.floor_id, source_player_id=player.id)

    def on_afterimage_struck(self, game, player, attacker) -> None:
        """`AfterImage.defenseSkill`: an enemy that swings at the afterimage loses track of
        the hero, is confused for a turn and pays for it."""
        if attacker is None or attacker.faction == player.faction:
            return
        if hasattr(attacker, "aggro_target_id"):
            attacker.enemy_seen.clear()
            attacker.aggro_target_id = None
            if attacker.ai_state == "hunting":
                attacker.ai_state = "wandering"
        add_buff(attacker.buffs, FEINT_CONFUSION, 1.0, stack_mode="extend")
        points = _pts(player, Talent.FEIGNED_RETREAT)
        if points > 0:
            add_buff(player.buffs, "haste", FEINT_HASTE_PER_POINT * points, level=1, stack_mode="extend")
        points = _pts(player, Talent.EXPOSE_WEAKNESS)
        if points > 0 and attacker is not None:
            add_buff(attacker.buffs, "vulnerable", FEINT_VULNERABLE_PER_POINT * points, level=1, stack_mode="extend")
            add_buff(attacker.buffs, "weakness", FEINT_VULNERABLE_PER_POINT * points, level=1, stack_mode="extend")
        if _pts(player, Talent.COUNTER_ABILITY) > 0:
            add_buff(player.buffs, COUNTER_ABILITY_TRACKER, 3.0, stack_mode="extend")


DUELIST_ARMOR_ABILITY_MAP: Dict[str, DuelistArmorAbility] = {
    ArmorAbilityType.CHALLENGE: ChallengeArmorAbility(),
    ArmorAbilityType.ELEMENTAL_STRIKE: ElementalStrikeArmorAbility(),
    ArmorAbilityType.FEINT: FeintArmorAbility(),
}


def get_duelist_armor_ability(ability_type: str) -> Optional[DuelistArmorAbility]:
    return DUELIST_ARMOR_ABILITY_MAP.get(ability_type)
