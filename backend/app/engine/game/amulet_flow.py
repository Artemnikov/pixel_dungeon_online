"""Amulet of Yendor victory flow (SPD Amulet / AmuletScene / Dungeon.win).

Multiplayer adaptation: one Amulet per run, and the whole party wins when its
holder ends the game (AmuletScene "Exit") or carries it out of depth 1. The
first victory ends the run for the entire room.
"""

import uuid
from typing import Dict, Optional, Set

from app.engine.entities.items.consumables import Amulet
from app.engine.entities.player import Player
from app.engine.dungeon.spd_levelgen.run_state import is_boss_level
from app.engine.game.constants import BADGE_IMAGES, RESPAWN_MAX_USES
from app.engine.game.players import RESPAWN_CAPABLE_DIFFICULTIES


VICTORY_KIND_WON = "won"
VICTORY_KIND_ASCENDED = "ascended"


class AmuletFlowMixin:
    def _init_run_state(self) -> None:
        self.amulet_obtained: bool = False
        self.ascending: bool = False
        self.highest_ascent: int = 0
        self.asc_stacks: float = 0.0
        self.asc_stacks_lowered: bool = False
        self.asc_damage_inc: Dict[str, float] = {}
        self.game_won: bool = False
        self.ascended: bool = False
        self.run_over: bool = False
        self.victory_kind: Optional[str] = None
        self.quest_scores: Dict[int, int] = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0}
        self.floors_explored_pct: Dict[int, float] = {}
        self.run_badges: Dict[str, Set[str]] = {}
        self._leaderboard_recorded: Set[str] = set()
        self._death_armor_tier: Dict[str, int] = {}
        self._run_uid: str = uuid.uuid4().hex
        self._reaped_players: Set[str] = set()

    @staticmethod
    def player_holds_amulet(player: Player) -> bool:
        return any(isinstance(it, Amulet) for it in player.belongings.all_items())

    def amulet_holder(self) -> Optional[Player]:
        for p in self.players.values():
            if self.player_holds_amulet(p):
                return p
        return None

    def amulet_state_payload(self) -> dict:
        holder = self.amulet_holder()
        return {
            "player_id": holder.id if holder else None,
            "depth": holder.floor_id if holder else None,
            "obtained": self.amulet_obtained,
            "ascending": self.ascending,
        }

    def on_amulet_picked_up(self, player: Player) -> None:
        """SPD Amulet.doPickUp: the first pickup refunds its time and opens the scene."""
        if self.amulet_obtained:
            return
        self.amulet_obtained = True
        self.refund_hero_turn(player)
        self.show_amulet_scene(player, show_text=True)

    def show_amulet_scene(self, player: Player, show_text: bool) -> None:
        """SPD Amulet.showAmuletScene (its afterCreate validates the badges)."""
        self.add_event("AMULET_SCENE", {"show_text": show_text}, player_id=player.id)
        for p in self.players.values():
            if p.is_alive:
                self._validate_victory_badges(p)

    # --- badges (banner only; nothing is persisted) ---------------------------

    def _display_badge(self, player: Player, badge: str) -> None:
        """SPD Badges.displayBadge: once per hero per run."""
        earned = self.run_badges.setdefault(player.id, set())
        if badge in earned:
            return
        earned.add(badge)
        self.add_event("BADGE_UNLOCKED", {"badge": badge, "image": BADGE_IMAGES[badge]},
                       player_id=player.id)

    def _validate_victory_badges(self, player: Player) -> None:
        """SPD Badges.validateVictory + validateChampion(activeChallenges)."""
        self._display_badge(player, "victory")
        challenges = len(self.challenges)
        if challenges >= 6:
            self._display_badge(player, "champion_3")
        elif challenges >= 3:
            self._display_badge(player, "champion_2")
        elif challenges >= 1:
            self._display_badge(player, "champion_1")

    def _validate_happy_end(self, player: Player) -> None:
        """SPD Badges.validateHappyEnd (the port has no remains items)."""
        self._display_badge(player, "happy_end")
        if self.ascending and not self.asc_stacks_lowered:
            self._display_badge(player, "pacifist_ascent")

    def amulet_scene_choice(self, player_id: str, exit_game: bool) -> None:
        """SPD AmuletScene btnExit ("Let's call it a day") / btnStay."""
        player = self.players.get(player_id)
        if not exit_game or player is None or not player.is_alive or player.is_downed:
            return
        if self.ascending or not self.player_holds_amulet(player):
            return
        self.end_run_victory(player, VICTORY_KIND_WON)

    def _is_finally_dead(self, player: Player) -> bool:
        if player.is_alive or player.pending_ankh:
            return False
        can_resurrect = (
            self.difficulty in RESPAWN_CAPABLE_DIFFICULTIES
            and not is_boss_level(player.floor_id)
            and player.respawns_used < RESPAWN_MAX_USES
        )
        return not can_resurrect

    def end_run_victory(self, holder: Player, kind: str) -> None:
        """SPD Dungeon.win(Amulet.class) for the whole party; freezes the run."""
        if self.run_over:
            return
        if kind == VICTORY_KIND_ASCENDED:
            self.ascended = True
        self.game_won = True
        self.victory_kind = kind

        winners = [p for p in self.players.values() if not self._is_finally_dead(p)]
        winner_ids = {p.id for p in winners}
        for p in winners:
            if kind == VICTORY_KIND_ASCENDED:
                self._validate_happy_end(p)
            for item in p.belongings.all_items():
                self.identify_kind(item, p)

        for p in self.players.values():
            is_winner = p.id in winner_ids
            sb = self._score_breakdown(p, victory=is_winner)
            if is_winner:
                self.add_event("VICTORY", {
                    "target": p.id,
                    "kind": kind,
                    "holder_id": holder.id,
                    "holder_name": holder.name,
                    "score_breakdown": sb,
                }, player_id=p.id)
            else:
                self.add_event("RUN_ENDED", {
                    "target": p.id,
                    "kind": kind,
                    "holder_id": holder.id,
                    "holder_name": holder.name,
                    "score_breakdown": sb,
                }, player_id=p.id)
            self.record_leaderboard_run(
                p,
                victory=is_winner,
                score_breakdown=sb,
                armor_tier=getattr(self, "_death_armor_tier", {}).get(p.id),
                force_update=is_winner,
            )

        for p in self.players.values():
            p.is_alive = False
            p.death_processed = True
            p.pending_ankh = False
        self.run_over = True
        self.mark_dirty()
