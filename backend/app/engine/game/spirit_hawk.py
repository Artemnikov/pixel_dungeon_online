# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/hero/abilities/huntress/SpiritHawk.java`.

Each Huntress owns at most one hawk on a floor: a fast, evasive familiar that
lasts 100 turns, never attacks unless directed, and shares its whole field of
vision with its owner. Cast again while it lives, the ability costs no charge
and no time and directs the hawk (`DirectableAlly.directTocell`). Eagle Eye
widens its sight (and, from +3, lets it sense nearby foes), Go for the Eyes
blinds and cripples what it strikes, Swift Spirit speeds it and gives it
guaranteed dodges.
"""
from __future__ import annotations

import random
import uuid
from typing import Any, Optional, Set, Tuple

from app.engine.entities.base import Position, chebyshev_distance
from app.engine.entities.mobs import HawkAlly
from app.engine.entities.player import Player
from app.engine.entities.talent_enum import Talent
from app.engine.game.constants import (
    ACTOR_TICK,
    EAGLE_EYE_MIND_VISION_FROM,
    GO_FOR_THE_EYES_BLINDNESS,
    GO_FOR_THE_EYES_CRIPPLE,
    SPIRIT_HAWK_COST,
    SPIRIT_HAWK_DURATION,
    SPIRIT_HAWK_SPEED,
    SPIRIT_HAWK_VIEW,
    SWIFT_SPIRIT_DODGES_PER_POINT,
    SWIFT_SPIRIT_SPEED_PER_POINT,
)
from app.engine.game.huntress_ability_base import HuntressArmorAbility, pts
from app.engine.game.shadow_clone import direct_to_cell
from app.engine.systems.combat import _dispel_stealth

NO_SPACE = "There is no free space near you."
NEIGHBOURS8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]
DIRECT_TEXTS = (
    "Your hawk moves to that position.",
    "Your hawk moves to follow you.",
    "Your hawk moves to attack!",
)


def living_hawk(floor, owner: Player) -> Optional[HawkAlly]:
    return next(
        (m for m in floor.mobs.values() if isinstance(m, HawkAlly) and m.is_alive and m.owner_id == owner.id),
        None,
    )


def view_distance(owner: Player) -> int:
    return SPIRIT_HAWK_VIEW + pts(owner, Talent.EAGLE_EYE)


def move_speed(owner: Player) -> float:
    return SPIRIT_HAWK_SPEED + SWIFT_SPIRIT_SPEED_PER_POINT * pts(owner, Talent.SWIFT_SPIRIT)


def dodges_allowed(owner: Player) -> int:
    return SWIFT_SPIRIT_DODGES_PER_POINT * pts(owner, Talent.SWIFT_SPIRIT)


def swift_spirit_dodge(hawk: HawkAlly) -> bool:
    """`HawkAlly.defenseSkill`: a Swift Spirit hawk is guaranteed to dodge its first attacks."""
    owner = hawk.owner_ref
    if owner is None or hawk.dodges_used >= dodges_allowed(owner):
        return False
    hawk.dodges_used += 1
    return True


def go_for_the_eyes(hawk: HawkAlly, enemy) -> None:
    """`HawkAlly.attackProc`: blind (and, from +3, cripple) what the hawk strikes."""
    owner = hawk.owner_ref
    points = pts(owner, Talent.GO_FOR_THE_EYES) if owner is not None else 0
    if points <= 0 or not hasattr(enemy, "add_buff"):
        return
    enemy.add_buff("blindness", duration=GO_FOR_THE_EYES_BLINDNESS[points], level=1, stack_mode="extend")
    if points in GO_FOR_THE_EYES_CRIPPLE:
        enemy.add_buff("cripple", duration=GO_FOR_THE_EYES_CRIPPLE[points], level=1, stack_mode="extend")


def hawk_sight(game, owner: Player) -> Set[Tuple[int, int]]:
    """What the owner sees through her hawk (`Level.heroMindFov`): the hawk's field
    of view, plus the cells around foes it senses with Eagle Eye +3."""
    floor = game._get_or_create_floor(owner.floor_id)
    cells: Set[Tuple[int, int]] = set()
    for hawk in floor.mobs.values():
        if not isinstance(hawk, HawkAlly) or not hawk.is_alive or hawk.owner_id != owner.id:
            continue
        seen = set(game.get_visible_tiles(hawk.pos, radius=game._view_distance(hawk), floor_id=owner.floor_id))
        cells |= seen
        eagle = pts(owner, Talent.EAGLE_EYE)
        if eagle >= EAGLE_EYE_MIND_VISION_FROM:
            reach = 1 + (eagle - 2)
            for mob in floor.mobs.values():
                if (mob.is_alive and (mob.pos.x, mob.pos.y) not in seen
                        and chebyshev_distance(hawk.pos.x, hawk.pos.y, mob.pos.x, mob.pos.y) <= reach):
                    cells.update((mob.pos.x + dx, mob.pos.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    return cells


def summon(owner: Player, x: int, y: int) -> HawkAlly:
    hawk = HawkAlly(
        id=f"spirit_hawk_{uuid.uuid4().hex[:8]}",
        pos=Position(x=x, y=y),
        owner_id=owner.id,
        owner_ref=owner,
        time_remaining=SPIRIT_HAWK_DURATION,
        speed=move_speed(owner),
        view_distance=view_distance(owner),
    )
    return hawk


class SpiritHawkArmorAbility(HuntressArmorAbility):
    """35% Charge: summon a hawk beside the hero. While it lives, casting again
    is free and directs it."""

    base_cost = SPIRIT_HAWK_COST

    def use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> bool:
        hawk = living_hawk(game._get_or_create_floor(player.floor_id), player)
        if hawk is None:
            return super().use(game, player, tx, ty)
        guard = self._class_guard(player)
        if guard is not None:
            return self.refuse(game, player, guard)
        if tx is None or ty is None:
            return self.refuse(game, player, "")
        direct_to_cell(game, player, hawk, tx, ty, DIRECT_TEXTS)
        game.refund_hero_turn(player)
        return True

    def can_use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]):
        guard = self._class_guard(player)
        if guard is not None:
            return False, guard
        charge_error = self._check_charge(player)
        if charge_error is not None:
            return False, charge_error
        if not self._spawn_points(game, player):
            return False, NO_SPACE
        return True, None

    @staticmethod
    def _spawn_points(game: Any, player: Player) -> list:
        floor = game._get_or_create_floor(player.floor_id)
        others = [p for p in game._players_on_floor(player.floor_id) if p.is_alive]
        points = []
        for dx, dy in NEIGHBOURS8:
            cx, cy = player.pos.x + dx, player.pos.y + dy
            if not (0 <= cx < floor.width and 0 <= cy < floor.height):
                continue
            if not floor.flags or not (floor.flags.passable[cy][cx] or floor.flags.avoid[cy][cx]):
                continue
            if any(m.is_alive and m.pos.x == cx and m.pos.y == cy for m in floor.mobs.values()):
                continue
            if any(p.is_alive and p.pos.x == cx and p.pos.y == cy for p in others):
                continue
            points.append((cx, cy))
        return points

    def perform(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> None:
        floor = game._get_or_create_floor(player.floor_id)
        x, y = random.choice(self._spawn_points(game, player))
        hawk = summon(player, x, y)
        floor.mobs[hawk.id] = hawk
        game.add_event("PLAY_SOUND", {"sound": "TELEPORT"}, floor_id=player.floor_id, source_player_id=player.id)
        _dispel_stealth(player)
        game.spend_hero(player, ACTOR_TICK)

