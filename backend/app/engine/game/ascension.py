"""SPD AscensionChallenge ("amulet's curse"), ported party-wide.

SPD ties the challenge to the single hero. Multiplayer adaptation: the curse,
its stack counter, `highestAscent` and the pacifist flag belong to the run, and
every living player carries the curse buff. A floor counts as newly ascended
the first time any cursed player reaches it.
"""

import random
from collections import deque
from typing import Dict, List, Optional, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.spd_levelgen.run_state import is_boss_level
from app.engine.entities.base import Faction, chebyshev_distance
from app.engine.entities.player import Player
from app.engine.game.constants import (
    ASCENSION_BECKON_DISTANCE,
    ASCENSION_BECKON_STACKS,
    ASCENSION_BLOCKER_BUFF,
    ASCENSION_BOSS_FLOOR_HEAL_FLAT,
    ASCENSION_BUFF,
    ASCENSION_CORRUPT_RESIST,
    ASCENSION_CORRUPT_RESIST_MIN,
    ASCENSION_DAMAGE_STACKS,
    ASCENSION_HASTE_STACKS,
    ASCENSION_KILL_STACK_DECAY,
    ASCENSION_KILL_STACK_DECAY_WEAK,
    ASCENSION_MAX_LEVEL_XP_PER_STACK,
    ASCENSION_SCALING_DEPTH,
    ASCENSION_SHOPKEEPER_FLEE_BELOW,
    ASCENSION_SLOW_STACKS,
    ASCENSION_SPAWN_DISTANCE,
    ASCENSION_SPAWN_TRIES,
    ASCENSION_STACKS_PER_FLOOR,
    ASCENSION_START_DEPTH,
    ASCENSION_STAT_MODIFIERS,
    PERMANENT_BUFF_DURATION,
    floor_depth,
    is_mining_floor,
)

_SPAWN_TILES = (
    TileType.FLOOR, TileType.FLOOR_WOOD, TileType.FLOOR_WATER,
    TileType.FLOOR_COBBLE, TileType.FLOOR_GRASS,
)

_HUNGER_STARVING = 450.0


def _class_lineage(obj) -> List[str]:
    return [c.__name__ for c in type(obj).__mro__]


def base_stat_modifier(mob) -> float:
    """AscensionChallenge.statModifier(ch), assuming the curse is active."""
    from app.engine.entities.mobs.transmog_rat import TransmogRat

    if isinstance(mob, TransmogRat):
        mob = mob.get_original()
        if mob is None:
            return 1.0
    if mob.has_buff(ASCENSION_BLOCKER_BUFF):
        return 1.0
    lineage = _class_lineage(mob)
    for name, mod in ASCENSION_STAT_MODIFIERS:
        if name in lineage:
            return mod
    return 1.0


def _is_boosted(mob) -> bool:
    return base_stat_modifier(mob) != 1.0


def _is_weak_kill(mob) -> bool:
    lineage = _class_lineage(mob)
    return "Ghoul" in lineage or "RipperDemon" in lineage


def asc_mod(entity) -> float:
    """The cached stat multiplier the combat code applies (1 for players)."""
    return getattr(entity, "asc_mod", 1.0)


def _survives_level_reset(mob) -> bool:
    """SPD Mob.reset(): True keeps the mob through the ascent level wipe."""
    from app.engine.entities.blacksmith_quest import Blacksmith
    from app.engine.entities.mobs import (
        DemonSpawner, Imp, Mimic, Piranha, RatKing, Shopkeeper, Statue, Wraith,
    )
    from app.engine.entities.quest_bosses import Ghost
    from app.engine.entities.wandmaker_quest import NewbornFireElemental, RotHeart, RotLasher, Wandmaker

    if isinstance(mob, Wraith):
        mob.ai_state = "wandering"
        return True
    if isinstance(mob, Mimic):
        if not getattr(mob, "disguised", False):
            mob.ai_state = "wandering"
        return True
    if isinstance(mob, NewbornFireElemental):
        return mob.faction == Faction.DUNGEON
    return isinstance(mob, (DemonSpawner, RotHeart, RotLasher, Piranha, Statue,
                            Ghost, Wandmaker, Blacksmith, Shopkeeper, RatKing, Imp))


class AscensionMixin:
    # --- shared queries ----------------------------------------------------

    def scaling_depth(self, floor_id: int) -> int:
        """SPD Dungeon.scalingDepth()."""
        return ASCENSION_SCALING_DEPTH if self.ascending else floor_depth(floor_id)

    def interfloor_teleport_allowed(self, player: Player) -> bool:
        """The Amulet and MiningLevel clauses of SPD Dungeon.interfloorTeleportAllowed()."""
        return not self.player_holds_amulet(player) and not is_mining_floor(player.floor_id)

    def _say_teleport_blocked(self, player: Player, key: str, text: str) -> None:
        self.add_event("MESSAGE", {"text": text, "key": key, "color": "warning"},
                       player_id=player.id)

    # --- starting the ascent (HallsBossLevel.activateTransition) -------------

    def maybe_prompt_ascension(self, player: Player) -> bool:
        """True if the depth-25 entrance must ask before letting the holder up."""
        if player.floor_id != ASCENSION_START_DEPTH or self.ascending:
            return False
        if not self.player_holds_amulet(player):
            return False
        player.pending_amulet_ascent = True
        self.add_event("ASCEND_PROMPT", {}, player_id=player.id)
        return True

    def confirm_ascend(self, player_id: str, accept: bool) -> None:
        player = self.players.get(player_id)
        if player is None:
            return
        pending = player.pending_amulet_ascent
        player.pending_amulet_ascent = False
        if not accept or not pending or not player.is_alive or player.is_downed:
            return
        if player.floor_id != ASCENSION_START_DEPTH or self.ascending:
            return
        if not self.player_holds_amulet(player):
            return
        floor = self._get_or_create_floor(player.floor_id)
        if floor.grid[player.pos.y][player.pos.x] != TileType.STAIRS_UP:
            return
        self.ascending = True
        self.highest_ascent = ASCENSION_START_DEPTH
        self._sync_ascension_buffs()
        self._move_player_to_floor(player, player.floor_id - 1, TileType.STAIRS_DOWN)
        self.add_event("STAIRS_UP", {"player": player.id}, player_id=player.id)

    # --- the curse buff ------------------------------------------------------

    def _stack_level(self) -> int:
        return int(round(self.asc_stacks * 2))

    def _sync_ascension_buffs(self) -> None:
        if not self.ascending:
            return
        level = self._stack_level()
        for p in self.players.values():
            if not p.is_alive:
                continue
            buff = p.get_buff(ASCENSION_BUFF)
            if buff is None:
                p.add_buff(ASCENSION_BUFF, duration=PERMANENT_BUFF_DURATION, level=level)
            else:
                buff.level = level
                buff.remaining = PERMANENT_BUFF_DURATION

    def _set_stacks(self, stacks: float) -> None:
        self.asc_stacks = max(0.0, stacks)
        self._sync_ascension_buffs()

    # --- level switch (onLevelSwitch + saySwitch) ----------------------------

    def _on_player_floor_switch(self, player: Player) -> None:
        if not self.ascending:
            return
        self._sync_ascension_buffs()
        depth = player.floor_id
        floor = self._get_or_create_floor(depth)
        just_ascended = False
        if depth < self.highest_ascent:
            self.highest_ascent = depth
            just_ascended = True
            if is_boss_level(depth):
                for p in self._players_on_floor(depth):
                    if p.is_alive and not p.is_downed:
                        p.hunger = max(0.0, p.hunger - _HUNGER_STARVING)
                        p.set_heal(float(p.get_total_max_hp()), 0.0, ASCENSION_BOSS_FLOOR_HEAL_FLAT)
            else:
                self._set_stacks(self.asc_stacks + ASCENSION_STACKS_PER_FLOOR)
                self._reset_hero_locked_doors(floor, depth)
                self._wipe_floor_for_ascent(floor, depth)
                self._spawn_ascent_mob(floor, depth, player)
        if self.highest_ascent < ASCENSION_SHOPKEEPER_FLEE_BELOW:
            self._shopkeepers_flee(floor, depth)
        self._say_switch(player, depth, just_ascended)

    def _reset_hero_locked_doors(self, floor, floor_id: int) -> None:
        patch = []
        for y in range(floor.height):
            for x in range(floor.width):
                if floor.grid[y][x] == TileType.HERO_LKD_DR:
                    floor.grid[y][x] = TileType.DOOR
                    floor.locked_doors.pop((x, y), None)
                    patch.append({"x": x, "y": y, "tile": TileType.DOOR})
        if patch:
            floor.rebuild_flags()
            self.add_event("MAP_PATCH", {"tiles": patch}, floor_id=floor_id)

    def _wipe_floor_for_ascent(self, floor, floor_id: int) -> None:
        for mob_id, mob in list(floor.mobs.items()):
            if mob.faction != Faction.DUNGEON or getattr(mob, "owner_id", None) is not None:
                continue
            if mob.type == "npc" or _survives_level_reset(mob):
                continue
            del floor.mobs[mob_id]

    def _distance_map(self, floor, start: Tuple[int, int]) -> Dict[Tuple[int, int], int]:
        flags = floor.flags
        dist = {start: 0}
        queue = deque([start])
        while queue:
            x, y = queue.popleft()
            d = dist[(x, y)] + 1
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    if (nx, ny) in dist or not (0 <= nx < floor.width and 0 <= ny < floor.height):
                        continue
                    if flags and not (flags.passable[ny][nx] or flags.avoid[ny][nx]):
                        continue
                    dist[(nx, ny)] = d
                    queue.append((nx, ny))
        return dist

    def _spawn_ascent_mob(self, floor, floor_id: int, player: Player) -> Optional[object]:
        """SPD Level.spawnMob(12): one wandering mob at least 12 steps away."""
        from app.engine.game.spd_adapter import random_regional_mob_class

        dist = self._distance_map(floor, (player.pos.x, player.pos.y))
        visible = set()
        for p in self._players_on_floor(floor_id):
            if p.is_alive:
                visible.update(self.get_visible_tiles(
                    p.pos, radius=self._view_distance(p), floor_id=floor_id, viewer_id=p.id))
        occupied = {(m.pos.x, m.pos.y) for m in floor.mobs.values() if m.is_alive}
        occupied |= {(p.pos.x, p.pos.y) for p in self._players_on_floor(floor_id)}
        cells = [
            (x, y) for y in range(floor.height) for x in range(floor.width)
            if floor.grid[y][x] in _SPAWN_TILES and (x, y) not in occupied and (x, y) not in visible
        ]
        if not cells:
            return None
        for _ in range(ASCENSION_SPAWN_TRIES):
            cell = random.choice(cells)
            if dist.get(cell, -1) >= ASCENSION_SPAWN_DISTANCE:
                break
        else:
            return None
        mob = self._spawn_mob_at(random_regional_mob_class(floor_id), cell[0], cell[1], floor_id)
        mob.ai_state = "wandering"
        floor.mobs[mob.id] = mob
        self.add_event("SPAWN_MOB", {"mob": mob.model_dump()}, floor_id=floor_id)
        return mob

    def _shopkeepers_flee(self, floor, floor_id: int) -> None:
        """SPD Shopkeeper.flee(): the keeper vanishes and its wares go with it."""
        from app.engine.entities.mobs import Shopkeeper

        keepers = [m for m in floor.mobs.values() if isinstance(m, Shopkeeper)]
        if not keepers:
            return
        for keeper in keepers:
            del floor.mobs[keeper.id]
            self.add_event("ELMO_BURST", {"x": keeper.pos.x, "y": keeper.pos.y, "count": 6}, floor_id=floor_id)
        for item_id, item in list(floor.items.items()):
            if getattr(item, "for_sale", False):
                del floor.items[item_id]
                if item.pos is not None:
                    self.add_event("ELMO_BURST", {"x": item.pos.x, "y": item.pos.y, "count": 4},
                                   floor_id=floor_id)
        self.add_event("MESSAGE", {"text": "The shopkeeper flees!", "key": "npc.shopkeeper.flee",
                                   "color": "negative"}, floor_id=floor_id)

    def _say(self, player: Player, key: str, text: str, color: str) -> None:
        self.add_event("MESSAGE", {"text": text, "key": f"ascension.{key}", "color": color},
                       player_id=player.id)

    def _say_switch(self, player: Player, depth: int, just_ascended: bool) -> None:
        stacks = self.asc_stacks
        if is_boss_level(depth):
            if just_ascended:
                for p in self._players_on_floor(depth):
                    self._say(p, "break", "You take a moment to catch your breath and feel your "
                                          "wounds begin to close!", "positive")
            return
        if depth == 1:
            self._say(player, "almost", "You feel Yog's grip on the amulet begin to weaken, "
                                        "you're almost there!", "negative")
        elif stacks >= ASCENSION_DAMAGE_STACKS:
            self._say(player, "damage", "The amulet begins radiating dark energy. It burns!", "negative")
        elif stacks >= ASCENSION_SLOW_STACKS:
            self._say(player, "slow", "The amulet starts to feel like a lead weight in your inventory!",
                      "negative")
        elif stacks >= ASCENSION_HASTE_STACKS:
            self._say(player, "haste", "The amulet begins hastening distant enemies!", "negative")
        elif stacks >= ASCENSION_BECKON_STACKS:
            self._say(player, "beckon", "The amulet begins calling out to distant enemies.", "negative")
        if stacks > ASCENSION_HASTE_STACKS and not self.asc_stacks_lowered:
            self._say(player, "weakenInfoNoKills", "If you defeat enemies the amulet's curse will weaken!",
                      "highlight")
        elif stacks > ASCENSION_DAMAGE_STACKS:
            self._say(player, "weakenInfo", "The amulet's curse can be weakened by defeating more enemies.",
                      "highlight")

    # --- per-mob hook (Mob.onAdd firstAdded, enemySpeedModifier) -------------

    def _ascension_mob_tick(self, mob, floor, floor_id: int) -> bool:
        """Runs at the top of every mob tick. Returns True if the mob is gone."""
        first_seen = not mob.asc_seen
        mob.asc_seen = True
        if not self.ascending:
            return False
        if not mob.asc_applied:
            mob.asc_applied = True
            mob.asc_mod = base_stat_modifier(mob)
            if first_seen and mob.asc_mod != 1.0 and mob.max_hp > 0:
                percent = mob.hp / mob.max_hp
                mob.max_hp = round(mob.max_hp * mob.asc_mod)
                mob.hp = round(mob.max_hp * percent)
        mob.asc_haste = self.asc_stacks >= ASCENSION_HASTE_STACKS and mob.faction == Faction.DUNGEON
        return self._ascension_npc_leaves(mob, floor, floor_id)

    def _ascension_npc_leaves(self, mob, floor, floor_id: int) -> bool:
        """Ghost / Wandmaker / Blacksmith / Imp act(): die(null) once the curse is active."""
        from app.engine.entities.blacksmith_quest import Blacksmith
        from app.engine.entities.mobs import Imp
        from app.engine.entities.quest_bosses import Ghost
        from app.engine.entities.wandmaker_quest import Wandmaker

        if not isinstance(mob, (Ghost, Wandmaker, Blacksmith, Imp)):
            return False
        mob.is_alive = False
        floor.mobs.pop(mob.id, None)
        self.add_event("DEATH", {"target": mob.id}, floor_id=floor_id)
        return True

    # --- per-turn act() --------------------------------------------------------

    def _ascension_player_turn(self, player: Player) -> None:
        if not self.ascending or not player.is_alive or player.is_downed:
            return
        self._sync_ascension_buffs()
        floor = self._get_or_create_floor(player.floor_id)
        self._beckon_enemies(player, floor)
        if self.asc_stacks >= ASCENSION_DAMAGE_STACKS and not is_boss_level(player.floor_id):
            inc = self.asc_damage_inc.get(player.id, 0.0) + (self.asc_stacks - 4) / 4.0
            if inc >= 1:
                dmg = int(inc)
                inc -= dmg
                player.death_cause = "ascension"
                dealt = player.take_damage(dmg)
                if player.is_alive:
                    player.death_cause = None
                self.add_event("DAMAGE", {"target": player.id, "amount": dealt, "source": "ascension"},
                               floor_id=player.floor_id)
                if not player.is_alive:
                    self._say(player, "onKill", "The dark energy consumes you...", "negative")
            self.asc_damage_inc[player.id] = inc
        else:
            self.asc_damage_inc[player.id] = 0.0

    def _beckon_enemies(self, player: Player, floor) -> None:
        if self.asc_stacks < ASCENSION_BECKON_STACKS:
            return
        from app.engine.game.ai_spd_common import beckon

        cursed = [p for p in self._players_on_floor(player.floor_id) if p.is_alive and not p.is_downed]
        for mob in floor.mobs.values():
            if not mob.is_alive or mob.faction != Faction.DUNGEON or mob.type == "npc":
                continue
            d = chebyshev_distance(mob.pos.x, mob.pos.y, player.pos.x, player.pos.y)
            if d <= ASCENSION_BECKON_DISTANCE:
                continue
            nearest = min(cursed, key=lambda p: chebyshev_distance(mob.pos.x, mob.pos.y, p.pos.x, p.pos.y))
            if nearest.id == player.id:
                beckon(self, mob, (player.pos.x, player.pos.y))

    # --- kills (processEnemyKill) -------------------------------------------

    def process_ascension_enemy_kill(self, mob, floor_id: int) -> None:
        from app.engine.entities.mobs.transmog_rat import TransmogRat

        if not self.ascending or mob.faction != Faction.DUNGEON:
            return
        target = mob
        if isinstance(mob, TransmogRat):
            target = mob.get_original()
            if target is None:
                return
        if not _is_boosted(target):
            return
        old = self.asc_stacks
        decay = ASCENSION_KILL_STACK_DECAY_WEAK if _is_weak_kill(target) else ASCENSION_KILL_STACK_DECAY
        self._set_stacks(old - decay)
        new = self.asc_stacks
        announce = False
        if not self.asc_stacks_lowered:
            self.asc_stacks_lowered = True
            announce = True
        elif new < ASCENSION_DAMAGE_STACKS and int(new / 2) != int(old / 2):
            announce = True
        cursed = [p for p in self._players_on_floor(floor_id) if p.is_alive]
        if announce:
            for p in cursed:
                self._say(p, "weaken", "You can feel the amulet's curse weaken slightly.", "positive")
        if old > new:
            for p in cursed:
                if p.level >= p.MAX_LEVEL:
                    p.earn_exp(round(ASCENSION_MAX_LEVEL_XP_PER_STACK * (old - new)))

    def ascension_corrupt_resist(self, mob) -> int:
        """SPD AscensionChallenge.AscensionCorruptResist(m)."""
        from app.engine.entities.mobs.transmog_rat import TransmogRat

        if not self.ascending:
            return mob.exp
        target = mob.get_original() if isinstance(mob, TransmogRat) else mob
        if target is None or target.has_buff(ASCENSION_BLOCKER_BUFF):
            return mob.exp
        lineage = _class_lineage(target)
        for name, value in ASCENSION_CORRUPT_RESIST.items():
            if name in lineage:
                return value
        if _is_boosted(target):
            return max(ASCENSION_CORRUPT_RESIST_MIN, target.exp)
        return target.exp
