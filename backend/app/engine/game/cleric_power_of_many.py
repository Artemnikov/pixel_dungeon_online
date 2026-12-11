# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/hero/abilities/cleric/PowerOfMany.java`.

Targeting an empty cell summons a Light Ally there; targeting one of the hero's
allies empowers it instead. Either way the ally carries `PowerBuff` for 100
turns and 25 shielding. While the hero's Light Ally lives the ability costs no
charge and no time and directs the ally (`DirectableAlly.directTocell`).
"""
from __future__ import annotations

import random
import uuid
from typing import Any, Optional, Set, Tuple

from app.engine.entities.base import Position
from app.engine.entities.mobs import LightAlly
from app.engine.entities.mobs.npcs import LIGHT_ALLY_CLASSES
from app.engine.entities.player import Player
from app.engine.game.cleric_ability_base import ClericArmorAbility
from app.engine.game.cleric_spell_base import powered_ally
from app.engine.game.buff_types.cleric_power import LIFE_LINK_PACT, POWER_BUFF, STASIS_BUFF
from app.engine.game.charm import set_barrier
from app.engine.game.constants import (
    ACTOR_TICK,
    LIGHT_ALLY_ATTACK_BONUS,
    LIGHT_ALLY_DEFENSE_BONUS,
    POWER_OF_MANY_COST,
    POWER_OF_MANY_DURATION,
    POWER_OF_MANY_SHIELD,
)
from app.engine.game.shadow_clone import direct_to_cell
from app.engine.systems.combat import _dispel_stealth

ALLY_EXISTS = "You already have an empowered ally."
NO_VISION = "You can't target a location you can't see."
ONLY_ALLIES = "You can only empower allies."
INVALID_TARGET = "You can't target that location."
DIRECT_TEXTS = (
    "Your light ally moves to that position.",
    "Your light ally moves to follow you.",
    "Your light ally moves to attack!",
)
NEIGHBOURS8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]


def stasis_ally(hero: Any) -> Optional[Any]:
    """SPD `Stasis.getStasisAlly`."""
    buff = hero.get_buff(STASIS_BUFF)
    return buff.state.ally if buff is not None else None


def power_sight(game: Any, hero: Any) -> Set[Tuple[int, int]]:
    """The hero's powered ally shares its field of view with her (`Level.heroMindFov`)."""
    ally = powered_ally(game, hero)
    if ally is None:
        return set()
    return set(game.get_visible_tiles(ally.pos, radius=game._view_distance(ally), floor_id=hero.floor_id))


def _hero_sees(game: Any, hero: Any, x: int, y: int) -> bool:
    """`Dungeon.level.heroFOV[cell]`: the hero's shared field of view (Spirit Hawk and powered ally sight too)."""
    from app.engine.game.boss_targets import player_fov
    return (x, y) in player_fov(game, hero)


def _occupied(game: Any, floor: Any, floor_id: int, x: int, y: int) -> bool:
    return game._entity_at(floor, floor_id, x, y, exclude_id="") is not None


def _walkable(floor: Any, x: int, y: int, flying: bool) -> bool:
    flags = floor.flags
    return bool(flags.passable[y][x] or (flying and flags.avoid[y][x]))


def release_stasis_ally(game: Any, hero: Any, buff: Any) -> None:
    """`Stasis.StasisBuff.act`: the ally steps out beside the hero, keeping its life link."""
    ally = buff.state.ally
    if ally is None:
        return
    floor_id = hero.floor_id
    floor = game._get_or_create_floor(floor_id)
    spawn = []
    for dx, dy in NEIGHBOURS8:
        x, y = hero.pos.x + dx, hero.pos.y + dy
        if 0 <= x < floor.width and 0 <= y < floor.height and not _occupied(game, floor, floor_id, x, y) \
                and _walkable(floor, x, y, ally.flying):
            spawn.append((x, y))
    if not spawn:
        dx, dy = random.choice(NEIGHBOURS8)
        spawn.append((hero.pos.x + dx, hero.pos.y + dy))
    x, y = random.choice(spawn)
    ally.pos = Position(x=x, y=y)
    ally.is_alive = True
    buff.state.ally = None
    floor.mobs[ally.id] = ally
    if hasattr(ally, "defend_pos"):
        ally.defend_pos = None
        ally.moving_to_defend = False
    pact = ally.get_buff(LIFE_LINK_PACT)
    if pact is not None:
        link = hero.add_buff(LIFE_LINK_PACT, duration=pact.remaining, stack_mode="extend")
        link.state.partner = ally
    game.add_event("TELEPORT", {"mob": ally.id, "x": x, "y": y}, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "TELEPORT"}, floor_id=floor_id, source_player_id=hero.id)
    hero.remove_buff(STASIS_BUFF)


class PowerOfManyArmorAbility(ClericArmorAbility):
    """35% Charge: empower an ally or summon a Light Ally; free to direct it."""

    base_cost = POWER_OF_MANY_COST

    def _allied_target(self, game: Any, player: Player, floor: Any, tx: int, ty: int) -> Tuple[Optional[Any], Optional[str]]:
        occupant = game._entity_at(floor, player.floor_id, tx, ty, exclude_id="")
        if occupant is None:
            if not (0 <= tx < floor.width and 0 <= ty < floor.height) or not floor.flags.passable[ty][tx] \
                    or floor.flags.avoid[ty][tx]:
                return None, INVALID_TARGET
            return None, None
        if occupant is player or occupant.faction != player.faction or getattr(occupant, "is_downed", False):
            return None, ONLY_ALLIES
        return occupant, None

    def _refusal(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> Optional[str]:
        """The `activate` branches that only warn; None when the ability can run."""
        if tx is None or ty is None:
            return ""
        floor = game._get_or_create_floor(player.floor_id)
        if not (0 <= tx < floor.width and 0 <= ty < floor.height):
            return INVALID_TARGET
        if not _hero_sees(game, player, tx, ty):
            return NO_VISION
        return self._allied_target(game, player, floor, tx, ty)[1]

    def _allied_exists(self, game: Any, player: Player) -> bool:
        return powered_ally(game, player) is not None or stasis_ally(player) is not None

    def can_use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]):
        guard = self._class_guard(player)
        if guard is not None:
            return False, guard
        if self._allied_exists(game, player):
            return False, ALLY_EXISTS
        refusal = self._refusal(game, player, tx, ty)
        if refusal is not None:
            return False, refusal
        charge_error = self._check_charge(player)
        if charge_error is not None:
            return False, charge_error
        return True, None

    def use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> bool:
        ally = powered_ally(game, player)
        if isinstance(ally, LightAlly):
            guard = self._class_guard(player)
            if guard is not None:
                return self.refuse(game, player, guard)
            if tx is None or ty is None:
                return self.refuse(game, player, "")
            direct_to_cell(game, player, ally, tx, ty, DIRECT_TEXTS)
            game.refund_hero_turn(player)
            return True
        return super().use(game, player, tx, ty)

    def perform(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> None:
        floor_id = player.floor_id
        floor = game._get_or_create_floor(floor_id)
        target, _ = self._allied_target(game, player, floor, tx, ty)
        if target is None:
            target = LightAlly(
                id=f"light_ally_{uuid.uuid4().hex[:8]}",
                pos=Position(x=tx, y=ty),
                attack_skill=player.level + 4 + LIGHT_ALLY_ATTACK_BONUS,
                defense_skill=player.level + LIGHT_ALLY_DEFENSE_BONUS,
                owner_id=player.id,
                owner_ref=player,
                hero_class=random.choice(LIGHT_ALLY_CLASSES),
            )
            floor.mobs[target.id] = target
            game.add_event("TELEPORT", {"mob": target.id, "x": tx, "y": ty}, floor_id=floor_id)
        target.add_buff(POWER_BUFF, duration=POWER_OF_MANY_DURATION, source_id=player.id)
        set_barrier(target, POWER_OF_MANY_SHIELD)
        game.add_event("PLAY_SOUND", {"sound": "CHARGEUP"}, floor_id=floor_id, source_player_id=player.id)
        _dispel_stealth(player)
        game.spend_hero(player, ACTOR_TICK)
