# Copyright (C) 2026 ArtemNikov
#
"""Crystal-quest mobs of the Troll Blacksmith MiningLevel (CrystalSpire.java,
CrystalGuardian.java, CrystalWisp.java)."""

from typing import ClassVar, List, Tuple

from pydantic import Field

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import EntityType, Faction, Position, chebyshev_distance
from app.engine.entities.player import Mob as MobEntity, DropEntry
from app.engine.game.constants import (
    CRYSTAL_GUARDIAN_HASTE_MIN_DISTANCE,
    CRYSTAL_GUARDIAN_PARALYSE_RANGE,
    CRYSTAL_GUARDIAN_QUEST_PENALTY_RANGE,
    CRYSTAL_GUARDIAN_UNREACHABLE_DISTANCE,
    CRYSTAL_SHATTER_WAKE_RANGE,
    CRYSTAL_SPIRE_GUARDIAN_BONUS_DAMAGE,
    CRYSTAL_SPIRE_GUARDIAN_CRIPPLE_SECS,
    CRYSTAL_SPIRE_WISP_BLIND_SECS,
    BLACKSMITH_QUEST_HIT_SCORE_PENALTY,
)

CRYSTAL_TILES = frozenset({TileType.MINE_CRYSTAL})
GUARDIAN_PASSABLE_TILES_BY_STATE = {"hunting": CRYSTAL_TILES}


class CrystalShatterListener(MobEntity):
    def on_crystal_shatter(self, game, x: int, y: int) -> None:
        from app.engine.game.ai_spd_common import beckon

        if chebyshev_distance(self.pos.x, self.pos.y, x, y) > CRYSTAL_SHATTER_WAKE_RANGE:
            return
        if self.ai_state in ("sleeping", "idle"):
            self.ai_state = "wandering"
        self.last_known_target_pos = Position(x=x, y=y)
        beckon(game, self, (x, y))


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

    pickaxe_only: ClassVar[bool] = True
    accepts_buffs: ClassVar[bool] = False
    crystal_wave_immune: ClassVar[bool] = True
    custom_ai: ClassVar[bool] = True

    def take_damage(self, amount: int, is_split_damage: bool = False) -> int:
        return 0

    def take_pickaxe_damage(self, amount: int) -> int:
        if not self.is_alive or amount <= 0:
            return 0
        return super().take_damage(amount)

    def pickaxe_strike(self, game, player, floor, dmg: int, next_attack_in_ms: int) -> bool:
        from app.engine.game.ai_crystal_spire import spire_pickaxe_strike
        return spire_pickaxe_strike(game, self, player, floor, dmg, next_attack_in_ms)

    def run_ai(self, game, floor, floor_id: int) -> None:
        from app.engine.game.ai_crystal_spire import update_crystal_spire
        update_crystal_spire(game, self, floor, floor_id)

    def on_death_world(self, game, floor, floor_id: int) -> None:
        from app.engine.game.ai_crystal_spire import spire_death_effects
        game.run_state.blacksmith_quest.boss_beaten = True
        spire_death_effects(game, self, floor, floor_id)


class CrystalGuardian(CrystalShatterListener):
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

    crystal_wave_bonus_damage: ClassVar[int] = CRYSTAL_SPIRE_GUARDIAN_BONUS_DAMAGE
    custom_ai: ClassVar[bool] = True

    @property
    def surprisable(self) -> bool:
        return not self.recovering

    @property
    def passable_tiles(self) -> frozenset:
        return GUARDIAN_PASSABLE_TILES_BY_STATE.get(self.ai_state, frozenset())

    def get_effective_defense_skill(self) -> int:
        if self.recovering:
            return 0
        return super().get_effective_defense_skill()

    def on_enter_tile(self, game, floor, floor_id: int) -> None:
        from app.engine.game.ai_crystal_guardian import shatter_crystal_underfoot
        shatter_crystal_underfoot(game, self, floor, floor_id)

    def run_ai(self, game, floor, floor_id: int) -> None:
        from app.engine.game.ai_crystal_guardian import update_crystal_guardian
        update_crystal_guardian(game, self, floor, floor_id)

    def on_crystal_shatter(self, game, x: int, y: int) -> None:
        if self.recovering:
            return
        super().on_crystal_shatter(game, x, y)

    def on_attacks_hero(self, game, hero) -> None:
        from app.engine.game.run_score import QUEST_BLACKSMITH
        floor = game.floors.get(hero.floor_id)
        if floor is not None and any(
            isinstance(m, CrystalSpire)
            and m.is_alive
            and m.hp != m.max_hp
            and chebyshev_distance(self.pos.x, self.pos.y, m.pos.x, m.pos.y) <= CRYSTAL_GUARDIAN_QUEST_PENALTY_RANGE
            for m in floor.mobs.values()
        ):
            return
        game.add_quest_score(QUEST_BLACKSMITH, BLACKSMITH_QUEST_HIT_SCORE_PENALTY)

    def on_crystal_wave_hit(self, game) -> None:
        self.add_buff("cripple", duration=CRYSTAL_SPIRE_GUARDIAN_CRIPPLE_SECS, level=1, stack_mode="extend")

    def crystal_wave_push_from(self, spire, nearest_player):
        if nearest_player is None:
            return super().crystal_wave_push_from(spire, nearest_player)
        return (nearest_player.pos.x, nearest_player.pos.y)

    def on_spire_roused(self, game, spire_cell, dist_map, player) -> None:
        from app.engine.game.ai_spd_common import beckon

        if self.ai_state == "hunting":
            return
        distance = dist_map.get((self.pos.x, self.pos.y), CRYSTAL_GUARDIAN_UNREACHABLE_DISTANCE)
        was_asleep = self.ai_state in ("sleeping", "idle")
        self.ai_state = "hunting"
        self.aggro_target_id = player.id
        beckon(game, self, spire_cell)
        if was_asleep and distance < CRYSTAL_GUARDIAN_PARALYSE_RANGE:
            self.add_buff(
                "paralysis", duration=float(CRYSTAL_GUARDIAN_PARALYSE_RANGE - distance), level=1, stack_mode="extend",
            )
        if not was_asleep and CRYSTAL_GUARDIAN_HASTE_MIN_DISTANCE < distance < CRYSTAL_GUARDIAN_UNREACHABLE_DISTANCE:
            self.add_buff(
                "haste",
                duration=float(round((distance - CRYSTAL_GUARDIAN_HASTE_MIN_DISTANCE) / 2.0)),
                level=1,
                stack_mode="extend",
            )

    def on_spire_death(self, game, floor, floor_id: int) -> None:
        from app.engine.game.ai_crystal_guardian import kill_guardian_from_spire
        kill_guardian_from_spire(game, self, floor, floor_id)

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


class CrystalWisp(CrystalShatterListener):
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

    passable_tiles: ClassVar[frozenset] = CRYSTAL_TILES
    crystal_wave_immune: ClassVar[bool] = True
    custom_ai: ClassVar[bool] = True

    def run_ai(self, game, floor, floor_id: int) -> None:
        from app.engine.game.ai_crystal_wisp import update_crystal_wisp
        update_crystal_wisp(game, self, floor, floor_id)

    def on_spire_roused(self, game, spire_cell, dist_map, player) -> None:
        from app.engine.game.ai_spd_common import beckon
        if self.ai_state != "hunting":
            beckon(game, self, spire_cell)

    def on_spire_death(self, game, floor, floor_id: int) -> None:
        self.add_buff("blindness", duration=CRYSTAL_SPIRE_WISP_BLIND_SECS, level=1, stack_mode="extend")

    def die(self, attacker=None, floor_mobs=None, tile_x=0, tile_y=0, players=None):
        self.flying = False
        super().die(attacker=attacker, floor_mobs=floor_mobs,
                    tile_x=tile_x, tile_y=tile_y, players=players)
