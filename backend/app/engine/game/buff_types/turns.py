# Copyright (C) 2026 ArtemNikov
#
"""Buffs whose `act()` runs once per hero turn (`player_turn` hook)."""

from dataclasses import dataclass

from app.engine.entities.buff_type import BuffType, register


@dataclass(slots=True)
class GravityChaosState:
    wait: int = 0


@register
class GravityChaos(BuffType):
    key = "gravity_chaos"
    hook_priority = {"player_turn": 4}
    State = GravityChaosState

    def player_turn(self, game, player, buff):
        from app.engine.game.gravity_chaos import gravity_chaos_turn
        gravity_chaos_turn(game, player)


@register
class PrismaticGuard(BuffType):
    key = "prismatic_guard"
    hook_priority = {"player_turn": 5}

    def player_turn(self, game, player, buff):
        from app.engine.game.prismatic_guard import prismatic_guard_turn
        prismatic_guard_turn(game, player)
