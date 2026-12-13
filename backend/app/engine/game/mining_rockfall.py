# Copyright (C) 2026 ArtemNikov
#
"""Damage, paralysis and kill handling for a character struck by a
MiningLevel falling rock (Gnoll rock throw, Geomancer/Sapper rockfall and
GnollRockfallTrap)."""

from __future__ import annotations

from typing import Optional, Tuple

from app.engine.entities.base import normal_int_range
from app.engine.entities.blacksmith_quest import GnollGuard
from app.engine.entities.player import Mob as MobEntity, Player
from app.engine.game.constants import (
    BLACKSMITH_QUEST_HIT_SCORE_PENALTY,
    ROCKFALL_DAMAGE_MAX,
    ROCKFALL_DAMAGE_MIN,
    ROCKFALL_GUARD_PARALYSIS_SECS,
    ROCKFALL_PARALYSIS_SECS,
)
from app.engine.game.run_score import QUEST_BLACKSMITH


def apply_rockfall_hit(
    game,
    ch,
    floor,
    floor_id: int,
    killer: Optional[MobEntity],
    *,
    triggerer_id: Optional[str] = None,
    emit_zero_damage: bool = True,
    penalize_player: bool = True,
    shake_on_hit: bool = False,
    paralyse_dead: bool = False,
) -> Tuple[int, int]:
    """Returns (rolled damage, damage dealt).

    Per-caller differences: the trap reports the triggering character's damage
    to its caller instead of emitting a DAMAGE event for it (`triggerer_id`),
    skips zero-damage events (`emit_zero_damage`), never docks the quest score
    (`penalize_player`) and paralyses even a character that just died
    (`paralyse_dead`); the rock throw adds a screen shake per hit
    (`shake_on_hit`)."""
    dmg = normal_int_range(ROCKFALL_DAMAGE_MIN, ROCKFALL_DAMAGE_MAX)
    dealt = ch.take_damage(dmg)
    if ch.id != triggerer_id and (emit_zero_damage or dealt > 0):
        game.add_event("DAMAGE", {"target": ch.id, "amount": dealt}, floor_id=floor_id)
    is_player = isinstance(ch, Player)
    if is_player and penalize_player:
        game.add_quest_score(QUEST_BLACKSMITH, BLACKSMITH_QUEST_HIT_SCORE_PENALTY)
    if shake_on_hit:
        if is_player:
            game.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)
        else:
            game.add_event("SCREEN_SHAKE", {"intensity": 1, "duration_ms": 500}, floor_id=floor_id)
    if ch.is_alive or paralyse_dead:
        para_dur = ROCKFALL_GUARD_PARALYSIS_SECS if isinstance(ch, GnollGuard) else ROCKFALL_PARALYSIS_SECS
        ch.add_buff("paralysis", duration=para_dur, level=1, stack_mode="extend")
    if not ch.is_alive and isinstance(ch, MobEntity):
        game._finish_kill(killer, ch, floor, floor_id)
    return dmg, dealt
