"""SPD Rankings.calculateScore, RegularLevel.levelExplorePercent and quest scores.

Hero-bound inputs (level, deepest floor, gold collected, held items) are per
player; floor exploration, boss and quest scores belong to the shared run.
"""

import uuid
from typing import Dict, Optional

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.spd_levelgen.run_state import is_boss_level
from app.engine.entities.base import Faction
from app.engine.entities.player import Player
from app.engine.game.constants import GAME_MODE_REALTIME, LEADERBOARD_MIN_LEVEL, MAX_FLOOR_ID, PUBLIC_ROOM_ID

QUEST_GHOST, QUEST_WANDMAKER, QUEST_BLACKSMITH, QUEST_IMP = 0, 1, 2, 3

_CRYSTAL_KEY_SPECIALS = ("PitRoom", "CrystalVaultRoom", "CrystalChoiceRoom", "CrystalPathRoom")
_UNOPENED_CHESTS = ("CHEST", "LOCKED_CHEST", "TOMB", "SKELETON", "REMAINS")
_ROOM_MARKING_TILES = (TileType.BARRICADE, TileType.LOCKED_DOOR, TileType.SECRET_DOOR)


def _room_at(rooms, x: int, y: int):
    """RegularLevel.room(pos): the first room whose interior holds the cell."""
    for idx, (left, top, right, bottom, _cls) in enumerate(rooms):
        if left < x < right and top < y < bottom:
            return idx
    return None


def _room_of_class(rooms, cls_name: str):
    for idx, room in enumerate(rooms):
        if room[4] == cls_name:
            return idx
    return None


class RunScoreMixin:
    # --- exploration ---------------------------------------------------------

    def level_explore_percent(self, floor) -> Optional[float]:
        """SPD RegularLevel.levelExplorePercent; None for non-regular levels."""
        from app.engine.entities.items.consumables import Key
        from app.engine.entities.items.union import Chest
        from app.engine.entities.mobs import Mimic

        rooms = floor.generation_meta.get("explore_rooms")
        if rooms is None or is_boss_level(floor.floor_id) or floor.floor_id >= MAX_FLOOR_ID:
            return None
        missed = set()

        for item in floor.items.values():
            if not item.levelgen or item.pos is None:
                continue
            is_chest = isinstance(item, Chest) and item.chest_type in _UNOPENED_CHESTS
            if not item.seen or is_chest or isinstance(item, Key):
                missed.add(_room_at(rooms, item.pos.x, item.pos.y))

        for blob in floor.blob_areas.values():
            if not any(v > 0 for v in blob.get("volume", {}).values()):
                continue
            if blob.get("type") == "eternal_fire":
                missed.add(_room_of_class(rooms, "MagicalFireRoom"))
            elif blob.get("type") == "sacrificial_fire":
                missed.add(_room_of_class(rooms, "SacrificeRoom"))

        statue_ids = set(floor.generation_meta.get("levelgen_statue_ids", []))
        for mob in floor.mobs.values():
            if not mob.is_alive or mob.faction == Faction.PLAYER:
                continue
            if mob.id in statue_ids:
                missed.add(_room_of_class(rooms, "StatueRoom"))
            elif isinstance(mob, Mimic):
                missed.add(_room_at(rooms, mob.pos.x, mob.pos.y))

        for y, row in enumerate(floor.grid):
            for x, tile in enumerate(row):
                if tile not in _ROOM_MARKING_TILES:
                    continue
                candidate = None
                for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                    room = _room_at(rooms, x + dx, y + dy)
                    if room is not None and (candidate is None or candidate not in missed):
                        candidate = room
                if candidate is not None:
                    missed.add(candidate)

        if any(rec.key_id == "crystal" and rec.depth == floor.floor_id
               for p in self.players.values() for rec in p.keys):
            for idx, room in enumerate(rooms):
                if room[4] in _CRYSTAL_KEY_SPECIALS:
                    missed.add(idx)

        return {0: 1.0, 1: 0.5, 2: 0.2}.get(len(missed), 0.0)

    def record_level_explored(self, floor_id: int) -> None:
        """SPD Dungeon.updateLevelExplored for a hot floor."""
        floor = self.floors.get(floor_id)
        if floor is None:
            return
        pct = self.level_explore_percent(floor)
        if pct is not None:
            self.floors_explored_pct[floor_id] = pct

    def _explored_floors(self) -> Dict[int, float]:
        for floor_id in list(self.floors.keys()):
            self.record_level_explored(floor_id)
        return self.floors_explored_pct

    # --- quest scores --------------------------------------------------------

    def add_quest_score(self, quest: int, amount: int) -> None:
        self.quest_scores[quest] = self.quest_scores.get(quest, 0) + amount

    def quest_penalty_on_attack(self, attacker, defender) -> None:
        """Quest-score penalties SPD charges when a quest enemy attacks the hero."""
        from app.engine.entities.base import chebyshev_distance
        from app.engine.entities.blacksmith_quest import CrystalGuardian, CrystalSpire
        from app.engine.entities.wandmaker_quest import DustWraith, RotLasher

        if not isinstance(defender, Player):
            return
        if isinstance(attacker, DustWraith):
            attacker.hero_attacks += 1
            if attacker.hero_attacks in (2, 3):
                self.add_quest_score(QUEST_WANDMAKER, -100)
        elif isinstance(attacker, RotLasher):
            self.add_quest_score(QUEST_WANDMAKER, -100)
        elif isinstance(attacker, CrystalGuardian):
            floor = self.floors.get(defender.floor_id)
            spire_near = False
            if floor is not None:
                for m in floor.mobs.values():
                    if (
                        isinstance(m, CrystalSpire)
                        and m.is_alive
                        and m.hp != m.max_hp
                        and chebyshev_distance(attacker.pos.x, attacker.pos.y, m.pos.x, m.pos.y) <= 8
                    ):
                        spire_near = True
                        break
            if not spire_near:
                self.add_quest_score(QUEST_BLACKSMITH, -100)

    def quest_penalty_on_miss(self, attacker, defender) -> None:
        """GreatCrab.defenseSkill: every melee attack it blocks from the hero."""
        from app.engine.entities.quest_bosses import GreatCrab

        if isinstance(defender, GreatCrab) and isinstance(attacker, Player):
            if defender.get_effective_defense_skill() >= 10 ** 9:
                self.add_quest_score(QUEST_GHOST, -50)

    def run_attack_proc(self, attacker, defender, floor=None) -> None:
        """attacker.attack_proc(defender) plus the quest penalties tied to it."""
        from app.engine.entities.quest_bosses import FetidRat, GnollTrickster

        if isinstance(attacker, GnollTrickster) and attacker.combo >= 1 and isinstance(defender, Player):
            self.add_quest_score(QUEST_GHOST, -50)
        ooze_before = defender.get_buff("ooze") if hasattr(defender, "get_buff") else None
        ooze_before = ooze_before.remaining if ooze_before is not None else 0.0
        attacker.attack_proc(defender)
        ooze_after = defender.get_buff("ooze") if hasattr(defender, "get_buff") else None
        if isinstance(attacker, FetidRat) and isinstance(defender, Player) \
                and ooze_after is not None and ooze_after.remaining > ooze_before and floor is not None \
                and floor.grid[defender.pos.y][defender.pos.x] != TileType.FLOOR_WATER:
            self.add_quest_score(QUEST_GHOST, -50)

    # --- SPD Rankings.calculateScore -----------------------------------------

    def _held_item_value(self, player: Player) -> int:
        return sum(item.value(identified=item.kind in self.identified_kinds)
                   for item in player.belongings.all_items())

    def _score_breakdown(self, player: Player, victory: bool) -> dict:
        from app.engine.entities.items.consumables import CorpseDust

        deepest = player.floors_explored
        progress = min(player.level * deepest * 65, 50_000)

        quest_scores = dict(self.quest_scores)
        if deepest >= 10 and any(isinstance(i, CorpseDust) for i in player.belongings.all_items()):
            quest_scores[QUEST_WANDMAKER] = 2000
        treasure = min(player.gold_collected + self._held_item_value(player), 20_000)

        explored = self._explored_floors()
        per_floor = len(explored) * 50
        explore = sum(round(pct * per_floor) for pct in explored.values())

        boss = sum(v for v in self.boss_scores.values() if v > 0)
        quest = sum(v for v in quest_scores.values() if v > 0)

        won = victory and self.game_won
        win_mult = 1.0 + (1.0 if won else 0.0) + (0.5 if won and self.ascended else 0.0)
        chal_mult = round((1.25 ** len(self.challenges)) * 20) / 20
        # Port-only Easy/Normal respawn penalties (multiplicative): own
        # respawns halve the score each time, witnessed teammates' respawns
        # shave 25% each (floored at 10%).
        respawn_mult = 0.5 ** player.respawns_used if player.respawns_used > 0 else 1.0
        witness_mult = max(0.1, 1.0 - 0.25 * player.witnessed_respawns) if player.witnessed_respawns > 0 else 1.0
        total = int((progress + treasure + explore + boss + quest) * win_mult * chal_mult
                    * respawn_mult * witness_mult)
        return {
            "kills": player.kills_count,
            "floors": deepest,
            "gold": player.gold_collected,
            "progress_score": progress,
            "treasure_score": treasure,
            "explore_score": explore,
            "boss_score": boss,
            "quest_score": quest,
            "win_multiplier": win_mult if win_mult > 1 else None,
            "challenge_multiplier": chal_mult if chal_mult > 1 else None,
            "respawn_multiplier": round(respawn_mult, 3) if respawn_mult < 1 else None,
            "witness_multiplier": round(witness_mult, 3) if witness_mult < 1 else None,
            "respawns_used": player.respawns_used,
            "witnessed_respawns": player.witnessed_respawns,
            "total_score": total,
            "victory": won,
            "kind": self.victory_kind if won else None,
            "ascent": self.highest_ascent or None,
        }

    def record_leaderboard_run(
        self,
        player: Player,
        *,
        victory: bool,
        score_breakdown: Optional[dict] = None,
        armor_tier: Optional[int] = None,
        force_update: bool = False,
    ) -> bool:
        from app.api.leaderboard import LeaderboardEntry, schedule_record_run, utc_now_iso

        recorded = getattr(self, "_leaderboard_recorded", None)
        if recorded is None:
            recorded = set()
            self._leaderboard_recorded = recorded
        if player.id in recorded and not force_update:
            return False

        if getattr(player, "is_admin", False):
            return False
        if player.faction != Faction.PLAYER:
            return False
        if bool(getattr(self, "seed_text", None)) and getattr(self, "game_id", None) != PUBLIC_ROOM_ID:
            return False
        if int(getattr(player, "level", 1) or 1) < LEADERBOARD_MIN_LEVEL:
            return False

        sb = score_breakdown if score_breakdown is not None else self._score_breakdown(player, victory=victory)
        score = int(sb.get("total_score", 0) or 0)
        if score <= 0:
            return False

        if armor_tier is None:
            armor_tier = int(getattr(getattr(player.belongings, "armor", None), "tier", 0) or 0)
        else:
            armor_tier = int(armor_tier)

        raw_subclass = getattr(getattr(player, "subclass_info", None), "subclass", None)
        if raw_subclass is None:
            subclass = None
        elif hasattr(raw_subclass, "value"):
            subclass = str(raw_subclass.value)
        else:
            subclass = str(raw_subclass)

        raw_diff = self.difficulty
        difficulty = str(raw_diff.value) if hasattr(raw_diff, "value") else str(raw_diff)

        raw_class = player.class_type
        class_type = str(raw_class.value) if hasattr(raw_class, "value") else str(raw_class)

        is_victory = bool(sb.get("victory", victory))
        victory_kind = sb.get("kind") if is_victory else None
        death_cause = None if is_victory else player.death_cause

        run_uid = getattr(self, "_run_uid", None)
        if not run_uid:
            run_uid = uuid.uuid4().hex
            self._run_uid = run_uid

        entry = LeaderboardEntry(
            id=f"{run_uid}_{player.id}",
            player_name=player.name,
            class_type=class_type,
            subclass=subclass,
            armor_tier=armor_tier,
            score=score,
            depth=int(sb.get("floors", player.floors_explored) or player.floors_explored),
            level=int(player.level),
            kills=int(sb.get("kills", player.kills_count)),
            gold=int(sb.get("gold", player.gold_collected)),
            difficulty=difficulty,
            challenges=len(getattr(self, "challenges", ()) or ()),
            victory=is_victory,
            victory_kind=victory_kind,
            death_cause=death_cause,
            game_mode=str(getattr(self, "game_mode", GAME_MODE_REALTIME) or GAME_MODE_REALTIME),
            respawns_used=int(player.respawns_used),
            created_at=utc_now_iso(),
        )
        schedule_record_run(entry)
        recorded.add(player.id)
        return True
