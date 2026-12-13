# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/hero/abilities/mage/WarpBeacon.java`.

Each Mage owns at most one beacon (`Player.warp_beacon`). With one placed, the
ability offers `teleport` (free in time, costs charge, more across floors with
Longrange Warp) or `clear`; without one it places a beacon, within
`4 * Remote Beacon` tiles of the Mage, taking one turn.
"""
from __future__ import annotations

import random
from collections import deque
from typing import Any, List, Optional, Tuple

from app.engine.entities.base import Position, chebyshev_distance
from app.engine.entities.buffs import remove_roots
from app.engine.entities.player import Player, WarpBeaconPlacement
from app.engine.entities.talent_enum import Talent
from app.engine.game.constants import (
    ACTOR_TICK,
    WARP_BEACON_COST,
    WARP_BEACON_FLOOR_COST_BASE,
    WARP_BEACON_FLOOR_COST_PER_LEVEL,
    WARP_BEACON_REMOTE_RANGE_PER_LEVEL,
    WARP_BEACON_TELEFRAG_DAMAGE,
    WARP_BEACON_TELEFRAG_SELF_DAMAGE,
    is_mining_floor,
)
from app.engine.game.mage_ability_base import MageArmorAbility, hero_damage_int_range, pts
from app.engine.game.visited_cells import is_visited_or_mapped
from app.engine.systems.combat import _dispel_stealth, deal_zap_damage

NEIGHBOURS8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]
TOO_FAR = "That location is too far!"
INVALID_BEACON = "You can't place a beacon there!"
NO_DEPTHS = "You can't warp between depths!"
NO_TELE = "The teleportation magic fails."


class WarpBeaconArmorAbility(MageArmorAbility):
    """35% Charge: place a beacon, then warp back to it at will."""

    base_cost = WARP_BEACON_COST

    def get_cost(self, player: Player) -> float:
        cost = super().get_cost(player)
        beacon = player.warp_beacon
        if beacon is not None and beacon.floor_id != player.floor_id:
            cost *= WARP_BEACON_FLOOR_COST_BASE - WARP_BEACON_FLOOR_COST_PER_LEVEL * pts(player, Talent.LONGRANGE_WARP)
        return cost

    def use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> bool:
        return self.use_with_option(game, player, tx, ty, None)

    def use_with_option(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int],
                        option: Optional[str]) -> bool:
        guard = self._class_guard(player)
        if guard is not None:
            return self.refuse(game, player, guard)
        if player.warp_beacon is None:
            return self._place(game, player, tx, ty)
        if option == "clear":
            player.warp_beacon = None
            game.refund_hero_turn(player)
            return True
        if option == "teleport":
            return self._teleport(game, player)
        game.refund_hero_turn(player)
        return False

    def perform(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> None:
        self._place(game, player, tx, ty)

    def _reachable(self, floor, src: Tuple[int, int], dst: Tuple[int, int]) -> bool:
        """`PathFinder.buildDistanceMap(target, passable | avoid)` reaching the hero."""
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

    def _place(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> bool:
        if tx is None or ty is None:
            tx, ty = player.pos.x, player.pos.y
        if is_mining_floor(player.floor_id):
            return self.refuse(game, player, NO_TELE)
        floor = game._get_or_create_floor(player.floor_id)
        if not (0 <= tx < floor.width and 0 <= ty < floor.height):
            return self.refuse(game, player, INVALID_BEACON)
        ok, err = self.can_use(game, player, tx, ty)
        if not ok:
            return self.refuse(game, player, err)
        if not is_visited_or_mapped(game, player, floor, tx, ty):
            return self.refuse(game, player, "")
        if chebyshev_distance(player.pos.x, player.pos.y, tx, ty) > (
                WARP_BEACON_REMOTE_RANGE_PER_LEVEL * pts(player, Talent.REMOTE_BEACON)):
            return self.refuse(game, player, TOO_FAR)
        flags = floor.flags
        if (flags.pit[ty][tx] or (flags.solid[ty][tx] and not flags.passable[ty][tx])
                or not (flags.passable[ty][tx] or flags.avoid[ty][tx])
                or not self._reachable(floor, (player.pos.x, player.pos.y), (tx, ty))):
            return self.refuse(game, player, INVALID_BEACON)
        self._spend(player)
        player.warp_beacon = WarpBeaconPlacement(x=tx, y=ty, floor_id=player.floor_id)
        game.add_event("PLAY_SOUND", {"sound": "TELEPORT"}, floor_id=player.floor_id, source_player_id=player.id)
        _dispel_stealth(player)
        game.spend_hero(player, ACTOR_TICK)
        return True

    def _teleport(self, game: Any, player: Player) -> bool:
        beacon = player.warp_beacon
        cross_floor = beacon.floor_id != player.floor_id
        if cross_floor and pts(player, Talent.LONGRANGE_WARP) == 0:
            return self.refuse(game, player, NO_DEPTHS)
        if is_mining_floor(player.floor_id) or is_mining_floor(beacon.floor_id):
            return self.refuse(game, player, NO_TELE)
        ok, err = self.can_use(game, player, None, None)
        if not ok:
            return self.refuse(game, player, err)
        self._spend(player)
        game.refund_hero_turn(player)
        if cross_floor:
            self._warp_to_floor(game, player, beacon)
        else:
            self._warp_on_floor(game, player, beacon)
        _dispel_stealth(player)
        return True

    def _warp_to_floor(self, game: Any, player: Player, beacon: WarpBeaconPlacement) -> None:
        if (
            not game.interfloor_teleport_allowed(player)
            or is_mining_floor(player.floor_id)
            or is_mining_floor(beacon.floor_id)
        ):
            game.add_event("MESSAGE", {"text": NO_TELE, "color": "warning"}, player_id=player.id)
            return
        from_floor = player.floor_id
        game._get_or_create_floor(beacon.floor_id)
        player.floor_id = beacon.floor_id
        player.pos = Position(x=beacon.x, y=beacon.y)
        game._invalidate_fov_cache()
        game._on_player_floor_switch(player)
        game.add_event("FLOOR_CHANGE", {
            "player": player.id, "from_floor": from_floor, "to_floor": beacon.floor_id,
            "x": beacon.x, "y": beacon.y,
        }, floor_id=beacon.floor_id, source_player_id=player.id)

    def _appear(self, game: Any, player: Player, floor, x: int, y: int) -> None:
        """`ScrollOfTeleportation.appear`: the hero lands on (x, y)."""
        from_x, from_y = player.pos.x, player.pos.y
        player.pos = Position(x=x, y=y)
        remove_roots(player)
        game._invalidate_fov_cache()
        game.add_event("TELEPORT", {"player": player.id, "from_x": from_x, "from_y": from_y, "x": x, "y": y},
                       floor_id=floor.floor_id)
        from app.engine.game.terrain_effects import press_cell
        press_cell(floor, (x, y), player, game=game)
        game._trigger_trap_if_needed(floor, player, floor.floor_id)

    def _char_at(self, game: Any, floor, player: Player, x: int, y: int):
        for mob in floor.mobs.values():
            if mob.is_alive and (mob.pos.x, mob.pos.y) == (x, y):
                return mob
        for other in game._players_on_floor(floor.floor_id):
            if other.id != player.id and other.is_alive and not other.is_downed and (other.pos.x, other.pos.y) == (x, y):
                return other
        return None

    def _warp_on_floor(self, game: Any, player: Player, beacon: WarpBeaconPlacement) -> None:
        floor = game._get_or_create_floor(player.floor_id)
        existing = self._char_at(game, floor, player, beacon.x, beacon.y)
        if existing is None:
            self._appear(game, player, floor, beacon.x, beacon.y)
            return
        telefrag = pts(player, Talent.TELEFRAG)
        if telefrag > 0:
            hero_hp = player.hp + player.get_total_shield()
            self_damage = min(WARP_BEACON_TELEFRAG_SELF_DAMAGE * telefrag, hero_hp - 1)
            dealt = deal_zap_damage(player, self_damage)
            game.add_event("DAMAGE", {"target": player.id, "amount": dealt}, floor_id=floor.floor_id)
            lo, hi = WARP_BEACON_TELEFRAG_DAMAGE
            damage = hero_damage_int_range(player, lo * telefrag, hi * telefrag)
            dealt = deal_zap_damage(existing, damage)
            game.add_event("DAMAGE", {"target": existing.id, "amount": dealt}, floor_id=floor.floor_id)
            game.add_event("PLAY_SOUND", {"sound": "HIT_CRUSH"}, floor_id=floor.floor_id, source_player_id=player.id)
            if not existing.is_alive and not isinstance(existing, Player):
                game._finish_kill(player, existing, floor, floor.floor_id)
        if existing.is_alive:
            to_push = player if "IMMOVABLE" in (getattr(existing, "properties", None) or []) else existing
            large = "LARGE" in (getattr(to_push, "properties", None) or [])
            candidates: List[Tuple[int, int]] = []
            for dx, dy in NEIGHBOURS8:
                x, y = beacon.x + dx, beacon.y + dy
                if not (0 <= x < floor.width and 0 <= y < floor.height):
                    continue
                if (not floor.flags.solid[y][x] and self._char_at(game, floor, player, x, y) is None
                        and (not large or floor.flags.open_space[y][x])):
                    candidates.append((x, y))
            random.shuffle(candidates)
            if not candidates:
                game.add_event("MESSAGE", {"text": NO_TELE, "color": "warning"}, player_id=player.id)
                return
            self._appear(game, player, floor, beacon.x, beacon.y)
            x, y = candidates[0]
            to_push.pos = Position(x=x, y=y)
            game.add_event("PUSH", {"target": to_push.id, "x": x, "y": y}, floor_id=floor.floor_id)
        else:
            self._appear(game, player, floor, beacon.x, beacon.y)
