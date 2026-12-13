# Copyright (C) 2026 ArtemNikov
#
"""Caves depths 12-14 Troll Blacksmith quest entities (actors/mobs/npcs/Blacksmith.java
+ Crystal and Gnoll MiningLevel mobs)."""

from __future__ import annotations

from typing import List, Optional, Tuple

from pydantic import BaseModel, Field, PrivateAttr

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import EntityType, Faction
from app.engine.entities.player import DropEntry, Mob as MobEntity


class PendingBoulders(BaseModel):
    sources: List[Tuple[int, int]]
    target: Tuple[int, int]
    ticks_left: int


class PendingRockfall(BaseModel):
    cells: List[Tuple[int, int]]
    ticks_left: int


class Blacksmith(MobEntity):
    name: str = "Troll Blacksmith"
    type: str = "npc"
    faction: str = Faction.PLAYER
    hp: int = 1
    max_hp: int = 1
    attack_skill: int = 0
    defense_skill: int = 0
    damage_min: int = 0
    damage_max: int = 0
    dr_min: int = 0
    dr_max: int = 0
    exp: int = 0
    max_lvl: int = -2
    loot_table: List[DropEntry] = []
    ai_state: str = "sleeping"
    never_wakes: bool = True
    properties: List[str] = ["IMMOVABLE"]

    def take_damage(self, amount: int, is_split_damage: bool = False):
        return 0

    def get_effective_defense_skill(self) -> int:
        return 10 ** 9


class CrystalSpire(MobEntity):
    name: str = "Crystal Spire"
    type: str = EntityType.BOSS
    faction: str = Faction.NEUTRAL
    hp: int = 300
    max_hp: int = 300
    attack_skill: int = 0
    defense_skill: int = 0
    damage_min: int = 6
    damage_max: int = 15
    dr_min: int = 0
    dr_max: int = 0
    exp: int = 20
    max_lvl: int = -2
    loot_table: List[DropEntry] = []
    ai_state: str = "passive"
    properties: List[str] = ["BOSS", "IMMOVABLE", "INORGANIC", "STATIC"]
    color_variant: int = 0
    hits: int = 0
    ability_cooldown: float = 1.0
    targeted_cells: List[List[Tuple[int, int]]] = Field(default_factory=list)
    pending_wave_ticks: int = Field(default=0, exclude=True)

    def allows_buff(self, buff_type: str) -> bool:
        return False

    def take_damage(self, amount: int, is_split_damage: bool = False) -> int:
        return 0

    def take_pickaxe_damage(self, amount: int) -> int:
        if not self.is_alive or amount <= 0:
            return 0
        return super().take_damage(amount)

    def takes_pickaxe_strike(self) -> bool:
        return True

    def pickaxe_strike(self, game, player, floor, dmg: int, next_attack_in_ms: int) -> bool:
        from app.engine.game.ai_crystal_spire import spire_pickaxe_strike
        return spire_pickaxe_strike(game, self, player, floor, dmg, next_attack_in_ms)

    def on_death_world(self, game, floor, floor_id: int) -> None:
        from app.engine.game.ai_crystal_spire import spire_death_effects
        spire_death_effects(game, self, floor, floor_id)


class CrystalGuardian(MobEntity):
    name: str = "Crystal Guardian"
    hp: int = 100
    max_hp: int = 100
    defense_skill: int = 14
    attack_skill: int = 20
    damage_min: int = 10
    damage_max: int = 16
    dr_min: int = 0
    dr_max: int = 10
    exp: int = 10
    max_lvl: int = -2
    loot_table: List[DropEntry] = []
    ai_state: str = "sleeping"
    properties: List[str] = ["MINIBOSS", "INORGANIC"]
    recovering: bool = False
    color_variant: int = 0
    recover_ticks: int = Field(default=0, exclude=True)

    def get_effective_defense_skill(self) -> int:
        if self.recovering:
            return 0
        return super().get_effective_defense_skill()

    def can_pass_blocked_tile(self, tile: int) -> bool:
        return tile == TileType.MINE_CRYSTAL and self.ai_state == "hunting"

    def on_enter_tile(self, game, floor, floor_id: int) -> None:
        from app.engine.game.ai_crystal_guardian import shatter_crystal_underfoot
        shatter_crystal_underfoot(game, self, floor, floor_id)

    def can_be_surprised(self) -> bool:
        return not self.recovering

    def hears_crystal_shatter(self) -> bool:
        return not self.recovering

    def take_damage(self, amount: int, is_split_damage: bool = False,
                    from_spire: bool = False) -> int:
        if from_spire:
            return super().take_damage(amount, is_split_damage=is_split_damage)
        if not self.is_alive or amount <= 0:
            return 0
        amount = self.buff_damage(amount, is_split_damage)
        if amount is None:
            return 0
        amount, _ = self.process_shields(amount)
        if self.recovering:
            self.hp = max(1, self.hp - amount)
            self.is_alive = True
            return max(0, amount)
        self.hp -= amount
        if self.hp <= 0:
            self.hp = 1
            self.is_alive = True
            self.recovering = True
            self.recover_ticks = 0
            for b in list(self.buffs):
                if b.type not in ("doom", "cripple"):
                    self.buffs.discard(b.type)
        return max(0, amount)

    def kill_from_spire(self) -> int:
        return self.take_damage(max(self.max_hp, self.hp), from_spire=True)


class CrystalWisp(MobEntity):
    name: str = "Crystal Wisp"
    hp: int = 30
    max_hp: int = 30
    defense_skill: int = 16
    attack_skill: int = 18
    damage_min: int = 5
    damage_max: int = 10
    dr_min: int = 0
    dr_max: int = 5
    exp: int = 7
    max_lvl: int = -2
    attack_range: int = 8
    flying: bool = True
    loot_table: List[DropEntry] = []
    properties: List[str] = ["INORGANIC"]
    color_variant: int = 0

    def can_pass_blocked_tile(self, tile: int) -> bool:
        return tile == TileType.MINE_CRYSTAL

    def hears_crystal_shatter(self) -> bool:
        return True

    def die(self, attacker=None, floor_mobs=None, tile_x=0, tile_y=0, players=None):
        self.flying = False
        super().die(attacker=attacker, floor_mobs=floor_mobs,
                    tile_x=tile_x, tile_y=tile_y, players=players)


class GnollRockCaster(MobEntity):
    partner_id: Optional[str] = None
    last_was_rockfall: bool = False
    pending_boulders: Optional[PendingBoulders] = Field(default=None, exclude=True)
    pending_rockfall: Optional[PendingRockfall] = Field(default=None, exclude=True)

    def on_staggered_tick(self, game, floor, floor_id: int) -> None:
        from app.engine.game.ai_gnoll_rocks import tick_gnoll_pending_abilities
        tick_gnoll_pending_abilities(game, self, floor, floor_id)


class GnollGeomancer(GnollRockCaster):
    name: str = "Gnoll Geomancer"
    type: str = EntityType.BOSS
    hp: int = 150
    max_hp: int = 150
    defense_skill: int = 0
    attack_skill: int = 20
    damage_min: int = 3
    damage_max: int = 6
    dr_min: int = 0
    dr_max: int = 6
    exp: int = 20
    max_lvl: int = -2
    view_distance: int = 12
    loot_table: List[DropEntry] = []
    ai_state: str = "sleeping"
    properties: List[str] = ["BOSS", "IMMOVABLE"]
    rock_armor: int = 50
    hits: int = 0
    ability_cooldown: float = 4.0
    sapper_spawns: Optional[List[Optional[Tuple[int, int]]]] = Field(default=None, exclude=True)
    pending_dash: bool = Field(default=False, exclude=True)

    def allows_buff(self, buff_type: str) -> bool:
        return self.ai_state != "sleeping"

    def takes_pickaxe_strike(self) -> bool:
        return self.rock_armor > 0

    def pickaxe_strike(self, game, player, floor, dmg: int, next_attack_in_ms: int) -> bool:
        from app.engine.game.ai_gnoll_geomancer import geomancer_pickaxe_strike
        return geomancer_pickaxe_strike(game, self, player, floor, dmg, next_attack_in_ms)

    def on_hit_resolved(self, game, floor, floor_id: int) -> None:
        if self.is_alive and self.pending_dash:
            from app.engine.game.ai_gnoll_geomancer import carve_rock_and_dash
            self.pending_dash = False
            carve_rock_and_dash(game, self, floor, floor_id)

    def on_death_world(self, game, floor, floor_id: int) -> None:
        from app.engine.game.ai_gnoll_geomancer import geomancer_death_effects
        geomancer_death_effects(game, self, floor, floor_id)

    def take_pickaxe_damage(self, amount: int, was_sleeping: bool = False) -> int:
        if not self.is_alive or amount <= 0:
            return 0
        if self.partner_id is not None:
            return 0
        if self.rock_armor <= 0:
            return self.take_damage(amount)
        dmg = min(amount, 15) if was_sleeping else amount
        dmg = min(dmg, self.rock_armor)
        self.rock_armor = max(0, self.rock_armor - dmg)
        return dmg

    def take_damage(self, amount: int, is_split_damage: bool = False) -> int:
        if not self.is_alive or amount <= 0:
            return 0
        if self.rock_armor > 0 or self.partner_id is not None:
            return 0

        hp_bracket = max(1, self.max_hp // 3)
        cur_bracket = self.hp // hp_bracket
        if cur_bracket >= 3:
            cur_bracket = 2
        in_final_bracket = cur_bracket == 0

        dealt = super().take_damage(amount, is_split_damage=is_split_damage)
        self.ability_cooldown -= dealt / 10.0

        new_bracket = self.hp // hp_bracket
        if new_bracket >= 3:
            new_bracket = 2

        if new_bracket != cur_bracket:
            min_hp = (cur_bracket - 1) * hp_bracket + 1
            if self.hp < min_hp:
                self.hp = min_hp
            if not in_final_bracket:
                self.is_alive = True
            self.rock_armor = 25
            self.pending_dash = True

        return dealt


class GnollSapper(GnollRockCaster):
    name: str = "Gnoll Sapper"
    hp: int = 45
    max_hp: int = 45
    defense_skill: int = 15
    attack_skill: int = 18
    damage_min: int = 1
    damage_max: int = 6
    dr_min: int = 0
    dr_max: int = 6
    exp: int = 10
    max_lvl: int = -2
    loot_table: List[DropEntry] = []
    ai_state: str = "sleeping"
    properties: List[str] = ["MINIBOSS"]
    spawn_pos: Optional[Tuple[int, int]] = None
    ability_cooldown: float = 5.0

    def take_damage(self, amount: int, is_split_damage: bool = False) -> int:
        dealt = super().take_damage(amount, is_split_damage=is_split_damage)
        self.ability_cooldown -= dealt / 10.0
        return dealt

    def release_partners(self, floor_mobs) -> None:
        if self.partner_id:
            partner = floor_mobs.get(self.partner_id)
            if partner is not None and getattr(partner, "partner_id", None) == self.id:
                partner.partner_id = None
        for m in floor_mobs.values():
            if getattr(m, "partner_id", None) == self.id:
                m.partner_id = None
        self.partner_id = None

    def on_death_world(self, game, floor, floor_id: int) -> None:
        self.release_partners(floor.mobs)

    def die(self, attacker=None, floor_mobs=None, tile_x=0, tile_y=0, players=None):
        if floor_mobs is not None:
            self.release_partners(floor_mobs)
        self.partner_id = None
        super().die(attacker=attacker, floor_mobs=floor_mobs,
                    tile_x=tile_x, tile_y=tile_y, players=players)


class GnollGuard(MobEntity):
    name: str = "Gnoll Guard"
    hp: int = 35
    max_hp: int = 35
    defense_skill: int = 15
    attack_skill: int = 20
    damage_min: int = 6
    damage_max: int = 12
    dr_min: int = 0
    dr_max: int = 6
    exp: int = 7
    max_lvl: int = -2
    partner_id: Optional[str] = None
    loot_table: List[DropEntry] = [
        DropEntry(item_kind="spear", chance=0.1, max_global=0),
    ]
    _spear_reach_attack: bool = PrivateAttr(default=False)

    def get_damage_min(self) -> int:
        return 16 if self._spear_reach_attack else self.damage_min

    def get_damage_max(self) -> int:
        return 22 if self._spear_reach_attack else self.damage_max

    def take_damage(self, amount: int, is_split_damage: bool = False) -> int:
        if self.partner_id is not None and amount > 0:
            amount = amount // 4
        return super().take_damage(amount, is_split_damage=is_split_damage)
