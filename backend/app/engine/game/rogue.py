# Copyright (C) 2026 ArtemNikov
#
"""Rogue class actions for GameInstance.

The state lives on the SPD buffs (`buff_types/rogue.py`): the Cloak of Shadows'
stealth and recharge, the Assassin's Preparation and the Freerunner's
Momentum. This mixin holds what the hero does with them: toggling the cloak,
spending Momentum and Preparation's blink strike.
"""

from collections import deque
from typing import Optional

from app.engine.entities.base import Position
from app.engine.entities.buffs import add_buff, get_buff, is_rooted, remove_buff
from app.engine.entities.player import Player
from app.engine.entities.talent_enum import Subclass
from app.engine.game.artifact_use import on_artifact_used
from app.engine.game.buff_types.rogue import (
    CLOAK_STEALTH,
    PREPARATION,
    activate_momentum,
    can_use_cloak,
    ensure_cloak_recharge,
    find_cloak,
    gain_momentum_stack,
    preparation_blink_distance,
)
from app.engine.game.constants import ACTOR_TICK, PERMANENT_BUFF_DURATION

_NEIGHBOURS8 = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))


class RogueMixin:
    def _rogue_message(self, player: Player, text: str) -> None:
        self.add_event("MESSAGE", {"text": text, "color": "warning"}, player_id=player.id)

    def _refuse_rogue_action(self, player: Player, text: str) -> bool:
        self._rogue_message(player, text)
        self.refund_hero_turn(player)
        return False

    # --- Cloak of Shadows --------------------------------------------------
    def toggle_cloak_stealth(self, player_id: str) -> bool:
        """`CloakOfShadows.execute(AC_STEALTH)`: hiding costs a turn, coming
        out of hiding is free."""
        player = self.players.get(player_id)
        if not player or not player.is_alive or player.is_downed:
            return False
        cloak = find_cloak(player)
        if cloak is None or player.has_buff("magic_immune"):
            return False

        if player.has_buff(CLOAK_STEALTH):
            remove_buff(player.buffs, CLOAK_STEALTH)
            if player.invisible <= 0:
                remove_buff(player.buffs, PREPARATION)
            self.refund_hero_turn(player)
            self.add_event("STEALTH", {"player": player.id, "active": False},
                           floor_id=player.floor_id, source_player_id=player.id)
            return True

        if not can_use_cloak(player, cloak):
            return self._refuse_rogue_action(player, "You need to equip the cloak first.")
        if cloak.cursed:
            return self._refuse_rogue_action(player, "The cloak is cursed.")
        if cloak.charge <= 0:
            return self._refuse_rogue_action(player, "The cloak has no charge.")

        self.spend_hero(player, ACTOR_TICK)
        add_buff(player.buffs, CLOAK_STEALTH, PERMANENT_BUFF_DURATION)
        on_artifact_used(self, player)
        self.add_event("PLAY_SOUND", {"sound": "MELD"}, floor_id=player.floor_id, player_id=player.id)
        self.add_event("STEALTH", {"player": player.id, "active": True},
                       floor_id=player.floor_id, source_player_id=player.id)
        return True

    def tick_rogue(self, player: Player, dt: float, moved: bool = False) -> None:
        ensure_cloak_recharge(player)

    # --- Momentum (Freerunner) --------------------------------------------
    def gain_momentum(self, player: Player) -> None:
        if player.subclass_info.subclass == Subclass.FREERUNNER:
            gain_momentum_stack(player)

    def trigger_momentum(self, player_id: str) -> bool:
        """`Momentum.doAction`: free, like every action indicator."""
        player = self.players.get(player_id)
        if not player or not player.is_alive or player.is_downed:
            return False
        if not activate_momentum(player):
            return False
        self.add_event("PLAY_SOUND", {"sound": "MISS", "pitch": 0.8}, floor_id=player.floor_id,
                       source_player_id=player.id)
        return True

    # --- Assassin Preparation blink-strike --------------------------------
    def _blink_cells(self, floor, origin: Position, limit: int) -> dict:
        """`PathFinder.buildDistanceMap(pos, passable | avoid, limit)`."""
        flags = floor.flags
        dist = {(origin.x, origin.y): 0}
        queue = deque([(origin.x, origin.y)])
        while queue:
            x, y = queue.popleft()
            d = dist[(x, y)]
            if d >= limit:
                continue
            for dx, dy in _NEIGHBOURS8:
                nx, ny = x + dx, y + dy
                if (nx, ny) in dist or not (0 <= nx < floor.width and 0 <= ny < floor.height):
                    continue
                if not (flags.passable[ny][nx] or flags.avoid[ny][nx]):
                    continue
                dist[(nx, ny)] = d + 1
                queue.append((nx, ny))
        return dist

    def preparation_strike(self, player_id: str, target_x: int, target_y: int) -> bool:
        """`Preparation.attack`: blink beside a visible enemy within the
        Preparation level's blink distance, then strike. A refused strike
        costs no time."""
        player = self.players.get(player_id)
        if not player or not player.is_alive or player.is_downed:
            return False
        if get_buff(player.buffs, PREPARATION) is None or player.invisible <= 0:
            return False

        floor = self._get_or_create_floor(player.floor_id)
        target = next((m for m in floor.mobs.values()
                       if m.is_alive and m.faction != player.faction
                       and m.pos.x == target_x and m.pos.y == target_y), None)
        if target is None or not self._is_in_los(player.pos, target.pos, floor_id=player.floor_id):
            return self._refuse_rogue_action(player, "You must target a visible enemy.")

        if self._get_distance(player.pos, target.pos) <= 1:
            self.move_entity(player.id, target.pos.x - player.pos.x, target.pos.y - player.pos.y)
            return True

        dist = self._blink_cells(floor, player.pos, preparation_blink_distance(player))
        occupied = {(m.pos.x, m.pos.y) for m in floor.mobs.values() if m.is_alive}
        best: Optional[tuple] = None
        for dx, dy in _NEIGHBOURS8:
            cell = (target.pos.x + dx, target.pos.y + dy)
            if cell in occupied or cell not in dist:
                continue
            if best is None or dist[cell] < dist[best] or (
                    dist[cell] == dist[best]
                    and self._get_distance(player.pos, Position(x=cell[0], y=cell[1]))
                    < self._get_distance(player.pos, Position(x=best[0], y=best[1]))):
                best = cell
        if best is None or is_rooted(player):
            return self._refuse_rogue_action(player, "The enemy is out of reach.")

        player.pos.x, player.pos.y = best
        self._invalidate_fov_cache()
        self.add_event("MOVE", {"entity": player.id, "x": best[0], "y": best[1]}, floor_id=player.floor_id)
        self.add_event("PLAY_SOUND", {"sound": "PUFF"}, floor_id=player.floor_id, source_player_id=player.id)
        self.move_entity(player.id, target.pos.x - best[0], target.pos.y - best[1])
        return True
