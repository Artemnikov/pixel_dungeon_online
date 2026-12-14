# Copyright (C) 2026 ArtemNikov
#
"""Troll Blacksmith MiningLevel pickaxe mining (Hero.actMine)."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Dict, Optional

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position, normal_int_range
from app.engine.entities.items.consumables import DarkGold
from app.engine.entities.items.equip import Pickaxe
from app.engine.game.buff_types.weapon_abilities import augment_damage
from app.engine.game.constants import DARK_GOLD_MESSAGE_INTERVAL, MINING_BASE_HUNGER, MINING_WALL_EXTRA_HUNGER
from app.engine.game.mining_common import NEIGHBOURS8
from app.engine.game.player_regen import add_hunger
from app.engine.game.visited_cells import refresh_visited
from app.engine.systems.combat import _dispel_stealth


@dataclass(frozen=True)
class MinedTile:
    result: int
    hunger: float
    sound: str
    shatters_crystals: bool = True
    yields_dark_gold: bool = False


MINED_TILES: Dict[int, MinedTile] = {
    TileType.WALL: MinedTile(TileType.EMPTY_DECO, MINING_BASE_HUNGER + MINING_WALL_EXTRA_HUNGER, "MINE"),
    TileType.WALL_DECO: MinedTile(TileType.EMPTY_DECO, MINING_BASE_HUNGER, "EVOKE", shatters_crystals=False, yields_dark_gold=True),
    TileType.MINE_CRYSTAL: MinedTile(TileType.FLOOR, MINING_BASE_HUNGER, "SHATTER"),
    TileType.MINE_BOULDER: MinedTile(TileType.EMPTY_DECO, MINING_BASE_HUNGER, "MINE"),
}


class MiningMixin:
    def _adjacent_crystals(self, floor, x: int, y: int) -> list:
        return [
            (x + dx, y + dy)
            for dx, dy in NEIGHBOURS8
            if 0 < x + dx < floor.width - 1
            and 0 < y + dy < floor.height - 1
            and floor.grid[y + dy][x + dx] == TileType.MINE_CRYSTAL
        ]

    def _collect_dark_gold(self, player, floor, x: int, y: int) -> None:
        gold = DarkGold(id=str(uuid.uuid4()), quantity=1)
        if not player.belongings.backpack.collect(gold):
            gold.pos = Position(x=player.pos.x, y=player.pos.y)
            floor.items[gold.id] = gold
            return
        total = sum(it.quantity for it in player.belongings.all_items() if isinstance(it, DarkGold))
        if total % DARK_GOLD_MESSAGE_INTERVAL == 0:
            self.add_event(
                "MESSAGE",
                {"text": f"You now have {total} dark gold ore."},
                floor_id=floor.floor_id,
                player_id=player.id,
            )

    def refuse_locked_item(self, player, item, verb: str) -> bool:
        if not item.locked_on(player.floor_id):
            return False
        self.add_event(
            "MESSAGE",
            {"text": f"You can't {verb} your pickaxe while in the mines!"},
            floor_id=player.floor_id,
            player_id=player.id,
        )
        return True

    def player_has_pickaxe(self, player) -> Optional[Pickaxe]:
        return next((item for item in player.belongings.all_items() if isinstance(item, Pickaxe)), None)

    def can_mine(self, player, floor, x: int, y: int) -> bool:
        return (
            floor.dungeon_branch.mineable
            and 0 < x < floor.width - 1
            and 0 < y < floor.height - 1
            and floor.grid[y][x] in MINED_TILES
            and self.player_has_pickaxe(player) is not None
        )

    def _mine_tile(self, player, floor, nx: int, ny: int) -> bool:
        if not self.can_mine(player, floor, nx, ny):
            return False
        mined = MINED_TILES[floor.grid[ny][nx]]

        step_dur = player.get_step_duration()
        player.action_until = max(player.action_until, time.time() + step_dur)
        self.spend_hero(player, 1.0)

        floor_id = floor.floor_id
        shattered = self._adjacent_crystals(floor, nx, ny) if mined.shatters_crystals else []

        add_hunger(player, mined.hunger)
        floor.grid[ny][nx] = mined.result
        patches = [{"x": nx, "y": ny, "tile": mined.result}]
        if mined.yields_dark_gold:
            self._collect_dark_gold(player, floor, nx, ny)
        self.add_event("PLAY_SOUND", {"sound": mined.sound, "x": nx, "y": ny}, floor_id=floor_id)

        for cx, cy in shattered:
            floor.grid[cy][cx] = TileType.FLOOR
            patches.append({"x": cx, "y": cy, "tile": TileType.FLOOR})

        self.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)
        if shattered:
            self.add_event("PLAY_SOUND", {"sound": "SHATTER", "x": nx, "y": ny}, floor_id=floor_id)

        floor.rebuild_flags()
        self._invalidate_fov_cache()
        refresh_visited(self, player, floor)

        if shattered:
            for mob in floor.mobs.values():
                if mob.is_alive:
                    mob.on_crystal_shatter(self, nx, ny)
        return True

    def _strike_mine_boss_with_pickaxe(self, player, mob, floor) -> bool:
        floor_id = floor.floor_id
        pickaxe = self.player_has_pickaxe(player)
        if pickaxe is None:
            self.add_event(
                "MESSAGE",
                {"text": "You need a pickaxe to break through this!"},
                floor_id=floor_id,
                player_id=player.id,
            )
            return False

        cooldown = pickaxe.attack_cooldown
        if not self.attack_ready(player, cooldown):
            return False

        now = time.time()
        player.last_attack_time = now
        self.spend_hero(player, cooldown)
        _dispel_stealth(player)

        lvl = pickaxe.buffed_lvl()
        dmg = max(1, augment_damage(pickaxe, normal_int_range(pickaxe.dmg_min(lvl), pickaxe.dmg_max(lvl))))
        next_attack_in_ms = round(max(0.0, now + cooldown - time.time()) * 1000)

        self.add_event("PLAY_SOUND", {"sound": "MINE", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
        return mob.pickaxe_strike(self, player, floor, dmg, next_attack_in_ms)
