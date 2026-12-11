# Copyright (C) 2026 ArtemNikov
#
"""Per-player per-tick updates: auto-move/pathing, heal ticks, passive regen,
combo/shield/berserk decay, and trinket procs. Extracted from TickMixin.update_tick.
"""

import time
from typing import Optional

from app.engine.entities.player import Player
from app.engine.game.constants import PATH_BLOCKED_GIVE_UP_TICKS
from app.engine.game.buff_types.warrior import hold_fast_factor
from app.engine.game.hero_action import HeroActionResult, hero_action_step
from app.engine.game.tick_steps import (
    advance_turn_accumulator,
    run_armor_charge_upkeep,
    run_class_tick_upkeep,
    run_player_heal_upkeep,
    run_player_turn_upkeep,
    run_shield_decay_upkeep,
    run_stationary_upkeep,
)


class PlayerTickMixin:
    def _emit_move_rejection_if_needed(self, player_id: str, x: int, y: int, seq: Optional[int] = None) -> None:
        already_emitted = any(
            e.get("type") == "MOVE_RESULT"
            and e.get("data", {}).get("entity") == player_id
            and (seq is None or e.get("data", {}).get("seq") == seq)
            for e in self.events
        )
        if not already_emitted:
            data = {"entity": player_id, "x": x, "y": y, "ok": False}
            if seq is not None:
                data["seq"] = seq
            self.add_event("MOVE_RESULT", data, player_id=player_id)

    def _process_player_movement(self, player: Player, pf, step_duration: float) -> None:
        if player.movement.has_queued_step():
            if player.movement.is_ready_for_step():
                step = player.movement.pop_step()
                pre_x, pre_y = player.pos.x, player.pos.y
                self.move_entity(player.id, step.dx, step.dy, seq=step.seq)
                if (player.pos.x, player.pos.y) != (pre_x, pre_y):
                    player.movement.on_step_executed(step.seq, step_duration, step.dx, step.dy)
                else:
                    player.movement.on_step_failed(step.seq)
                    self._emit_move_rejection_if_needed(player.id, pre_x, pre_y, seq=step.seq)
        elif player.movement.has_intent():
            now = time.time()
            if player.movement.move_intent is not None:
                dx, dy = player.movement.move_intent
                if now - player.movement.last_auto_move_time >= step_duration:
                    player.movement.initial_step_pending = False
                    player.movement.last_auto_move_time = now
                    pre_x, pre_y = player.pos.x, player.pos.y
                    self.move_entity(player.id, dx, dy)
                    if (player.pos.x, player.pos.y) == (pre_x, pre_y):
                        self._emit_move_rejection_if_needed(player.id, pre_x, pre_y)
        elif player.movement.has_hero_action():
            if player.movement.is_ready_for_step():
                pre_x, pre_y = player.pos.x, player.pos.y
                result = hero_action_step(self, player)
                if result in (HeroActionResult.STEPPED, HeroActionResult.BUMPED):
                    player.movement.path_blocked_ticks = 0
                    player.movement.on_step_executed(None, step_duration)
                elif result in (HeroActionResult.ACTED_ATTACK, HeroActionResult.ACTED_FREE):
                    player.movement.path_blocked_ticks = 0
                elif result == HeroActionResult.REJECTED:
                    player.movement.on_step_failed(None)
                    self._emit_move_rejection_if_needed(player.id, pre_x, pre_y)
                elif result == HeroActionResult.BLOCKED:
                    player.movement.path_blocked_ticks += 1
                    if player.movement.path_blocked_ticks > PATH_BLOCKED_GIVE_UP_TICKS:
                        player.movement.clear_hero_action()
                        player.movement.path_blocked_ticks = 0

    def _tick_player(self, player: Player, dt: float) -> None:
        if player.is_downed or not player.is_alive:
            return

        pf = self._get_or_create_floor(player.floor_id)
        enemies_nearby = self._has_enemies_nearby(pf, player, radius=3)
        step_duration = player.get_step_duration(enemies_nearby=enemies_nearby)  # real seconds
        self._process_player_movement(player, pf, step_duration)

        run_player_heal_upkeep(self, player, dt)

        # Per-turn accumulator: fires once per game turn (~1 second) regardless
        # of tick rate, so these cooldowns / charges are tick-rate-independent.
        # The turn-based cooldowns/charges below (armor charge, berserk/seal
        # cooldowns, Fury turns, ChaoticCenser) intentionally run on SPD's
        # turn-of-20-tick cadence rather than every 20Hz tick.
        is_turn = advance_turn_accumulator(player)
        run_armor_charge_upkeep(player, is_turn)

        moved = player.movement.is_active()
        run_class_tick_upkeep(self, player, dt, moved)
        run_stationary_upkeep(player, moved)

        # Hold Fast (warrior T3): while stationary, slows combo/shield
        # decay and the Broken Seal cooldown (0% decay at +3).
        hf_factor = hold_fast_factor(player)

        # self._apply_hunger_tick(player)  # disabled per request

        run_shield_decay_upkeep(player, is_turn)
        run_player_turn_upkeep(self, player, is_turn)

        # Class-specific per-turn abilities (Broken Seal, Berserk, combo,
        # Fury): data in -> select the ticker by class_type id -> run it.
        # Runs after shield decay to preserve the original ordering (in the
        # old code the warrior blocks followed these shared ticks).
        self._tick_player_by_class_type(player, dt, is_turn, hf_factor)

    # -----------------------------------------------------------------------
    # Class-specific per-turn tickers, keyed by class_type id and resolved via
    # a dict lookup (data in -> select by id -> run the handler) instead of a
    # growing if/else ladder. Only classes with per-turn abilities register a
    # ticker; the rest fall through with no additional work.
    # -----------------------------------------------------------------------
    _PLAYER_CLASS_TICKERS: dict = {}

    def _tick_player_by_class_type(self, player: Player, dt: float, is_turn: bool, hf_factor: float) -> None:
        """Route this player's per-turn abilities by class_type to their
        dedicated ticker method. Shared ticks (armor charge, shields,
        trinkets) stay in _tick_player; class-owned abilities live here."""
        ticker = self._PLAYER_CLASS_TICKERS.get(player.class_type)
        if ticker is not None:
            getattr(self, ticker)(player, dt, is_turn, hf_factor)
