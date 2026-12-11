# Copyright (C) 2026 ArtemNikov
#
"""SPD `Char.canInteract` / `Char.interact` with an ally from afar (Ally Warp)."""

from collections import deque

from app.engine.entities.base import chebyshev_distance


def _reachable(floor, start, goal) -> bool:
    """SPD `PathFinder.buildDistanceMap` over passable or avoid cells."""
    flags = floor.flags
    seen = {start}
    frontier = deque([start])
    while frontier:
        x, y = frontier.popleft()
        if (x, y) == goal:
            return True
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                cx, cy = x + dx, y + dy
                if (cx, cy) in seen or not (0 <= cx < floor.width and 0 <= cy < floor.height):
                    continue
                if (cx, cy) != goal and not (flags.passable[cy][cx] or flags.avoid[cy][cx]):
                    continue
                seen.add((cx, cy))
                frontier.append((cx, cy))
    return False


def interact_reach(player, ally) -> int:
    """SPD `Char.canInteract` range beyond a step: Ally Warp's, or Perfect
    Copy's for the hero's own Shadow Clone; 0 when only walking swaps places."""
    from app.engine.game.shadow_clone import perfect_copy_reach
    warp = player.talents.fold("ally_interact_range", 1)
    return max(warp if warp > 1 else 0, perfect_copy_reach(player, ally))


class AllyWarpMixin:
    def ally_interact(self, player_id: str, ally_id: str) -> None:
        """The hero interacts with an ally within `interact_reach`: they trade
        places at once, however far the ally stands."""
        player = self.players.get(player_id)
        if not player or not player.is_alive or player.is_downed:
            return
        floor = self._get_or_create_floor(player.floor_id)
        ally = floor.mobs.get(ally_id)
        if ally is None or not ally.is_alive or ally.faction != player.faction or "IMMOVABLE" in ally.properties:
            return
        reach = interact_reach(player, ally)
        if reach <= 0 or chebyshev_distance(player.pos.x, player.pos.y, ally.pos.x, ally.pos.y) > reach:
            return
        hero_cell = (player.pos.x, player.pos.y)
        ally_cell = (ally.pos.x, ally.pos.y)
        if not _reachable(floor, hero_cell, ally_cell):
            return
        player.pos, ally.pos = ally.pos, player.pos
        for entity, key in ((player, "player"), (ally, "mob")):
            self.add_event("TELEPORT", {key: entity.id, "x": entity.pos.x, "y": entity.pos.y}, floor_id=player.floor_id)
        self.add_event("PLAY_SOUND", {"sound": "TELEPORT"}, floor_id=player.floor_id)
