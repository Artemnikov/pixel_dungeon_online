# Copyright (C) 2026 ArtemNikov
#
"""Rogue armor abilities: Smoke Bomb, Death Mark and Shadow Clone
(actors/hero/abilities/rogue/). Charge costs, Heroic Energy and the SPD time
each use takes live on the ability classes; a refused use costs no charge and
no time."""
from __future__ import annotations

import random
import uuid
from collections import deque
from typing import Any, ClassVar, Dict, Optional, Tuple

from app.engine.entities.base import Position, factions_hostile
from app.engine.entities.buffs import add_buff, is_rooted, remove_buff
from app.engine.entities.player import CharacterClass, Mob, Player
from app.engine.entities.talent_enum import ArmorAbilityType, Talent
from app.engine.game.armor_ability_base import ArmorAbilityBase, resolve_target_entity as _find_target
from app.engine.game.buff_types.rogue import DOUBLE_MARK_TRACKER, dispel_invisibility, mark_for_death
from app.engine.game.constants import (
    ACTOR_TICK,
    DOUBLE_MARK_COST_FACTOR,
    DOUBLE_MARK_WINDOW,
    HASTY_RETREAT_BASE_TURNS,
    NINJA_LOG_HP_PER_POINT,
    CLONED_ARMOR_RATIO,
    PERFECT_COPY_RATIO,
    SHADOW_BLADE_RATIO,
    SHADOW_CLONE_DAMAGE,
    SHADOW_CLONE_HP,
    SHADOW_STEP_COST_FACTOR,
    SMOKE_BOMB_BLIND_FACTOR,
    SMOKE_BOMB_RANGE,
)

# Rogue armor ability base charge costs (SPD baseChargeUse).
COST_SMOKE_BOMB = 50
COST_DEATH_MARK = 25
COST_SHADOW_CLONE = 35
SMOKE_BOMB_BLIND_TURNS = 10.0

_NEIGHBOURS8 = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))


def _pts(player: Player, talent: str) -> int:
    return player.talents.points(talent)


def _owned_mobs(floor, owner_id: str, mob_type: str):
    return [m for m in floor.mobs.values() if m.type == mob_type and getattr(m, "owner_id", None) == owner_id]


class RogueArmorAbility(ArmorAbilityBase):
    """SPD `ArmorAbility.chargeUse` with Heroic Energy; a refused use costs no time."""

    base_cost: int = COST_SMOKE_BOMB
    required_class: ClassVar[str] = CharacterClass.ROGUE

    def get_cost(self, player: Player) -> float:
        return self.base_cost * player.talents.fold("charge_use", 1.0)

    def refuse(self, game: Any, player: Player, text: str) -> bool:
        game.add_event("MESSAGE", {"text": text, "color": "warning"}, player_id=player.id)
        game.refund_hero_turn(player)
        return False

    def use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> bool:
        ok, err = self.can_use(game, player, tx, ty)
        if not ok:
            return self.refuse(game, player, err)
        self._spend(player)
        self.perform(game, player, tx, ty)
        return True


class SmokeBombArmorAbility(RogueArmorAbility):
    """Blink up to 6 steps, blinding the foes beside where the hero stood.

    Shadow Step makes an invisible hero's blink cheaper, free of time and
    silent; Body Replacement leaves a Ninja Log behind; Hasty Retreat hides
    and hastens the hero."""

    base_cost = COST_SMOKE_BOMB

    def _shadow_stepping(self, player: Player) -> bool:
        return player.invisible > 0 and _pts(player, Talent.SHADOW_STEP) > 0

    def get_cost(self, player: Player) -> float:
        cost = super().get_cost(player)
        if self._shadow_stepping(player):
            cost *= SHADOW_STEP_COST_FACTOR ** _pts(player, Talent.SHADOW_STEP)
        return cost

    @staticmethod
    def _reachable(floor, origin: Position, limit: int) -> set:
        """`PathFinder.buildDistanceMap(pos, passable | avoid, limit)`."""
        flags = floor.flags
        seen = {(origin.x, origin.y): 0}
        queue = deque([(origin.x, origin.y)])
        while queue:
            x, y = queue.popleft()
            if seen[(x, y)] >= limit:
                continue
            for dx, dy in _NEIGHBOURS8:
                nx, ny = x + dx, y + dy
                if (nx, ny) in seen or not (0 <= nx < floor.width and 0 <= ny < floor.height):
                    continue
                if flags.passable[ny][nx] or flags.avoid[ny][nx]:
                    seen[(nx, ny)] = seen[(x, y)] + 1
                    queue.append((nx, ny))
        return set(seen)

    def can_use(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> Tuple[bool, Optional[str]]:
        guard = self._class_guard(player)
        if guard is not None:
            return False, guard
        if tx is None or ty is None:
            return False, "Target position required"
        here = (tx, ty) == (player.pos.x, player.pos.y)
        if not here and is_rooted(player):
            return False, "You are rooted."
        floor = game._get_or_create_floor(player.floor_id)
        if not (0 <= tx < floor.width and 0 <= ty < floor.height):
            return False, "Target out of bounds"
        if (tx, ty) not in self._reachable(floor, player.pos, SMOKE_BOMB_RANGE) or not game._is_in_los(
                player.pos, Position(x=tx, y=ty), floor_id=player.floor_id):
            return False, "You can only blink to a visible spot within 6 steps."
        if not here and game._entity_at(floor, player.floor_id, tx, ty, exclude_id=player.id,
                                        active_players_only=True) is not None:
            return False, "You can only blink to a visible spot within 6 steps."
        charge_error = self._check_charge(player)
        if charge_error is not None:
            return False, charge_error
        return True, None

    def perform(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> None:
        floor = game._get_or_create_floor(player.floor_id)
        shadow_stepping = self._shadow_stepping(player)

        if not shadow_stepping:
            for mob in list(floor.mobs.values()):
                if (mob.is_alive and factions_hostile(player.faction, mob.faction)
                        and max(abs(mob.pos.x - player.pos.x), abs(mob.pos.y - player.pos.y)) <= 1):
                    add_buff(mob.buffs, "blindness", duration=SMOKE_BOMB_BLIND_TURNS * SMOKE_BOMB_BLIND_FACTOR,
                             level=1, stack_mode="extend")
                    if getattr(mob, "ai_state", "") == "hunting":
                        mob.ai_state = "wandering"

            body_replacement = _pts(player, Talent.BODY_REPLACEMENT)
            if body_replacement > 0:
                for log in [m for m in floor.mobs.values() if m.type == "ninja_log"]:
                    log.is_alive = False
                    game.add_event("DEATH", {"target": log.id}, floor_id=player.floor_id)
                hp = NINJA_LOG_HP_PER_POINT * body_replacement
                log = Mob(
                    id=f"ninja_log_{uuid.uuid4().hex[:8]}",
                    name="Ninja Log",
                    type="ninja_log",
                    pos=Position(x=player.pos.x, y=player.pos.y),
                    hp=hp, max_hp=hp,
                    attack=0, defense=0,
                    defense_skill=0,
                    dr_min=body_replacement, dr_max=3 * body_replacement,
                    properties=["INORGANIC"],
                    faction=player.faction,
                )
                log.owner_id = player.id
                floor.mobs[log.id] = log
                game.add_event(
                    "SPAWN", {"entity": log.id, "x": log.pos.x, "y": log.pos.y, "kind": "ninja_log"},
                    floor_id=player.floor_id,
                )

            retreat = _pts(player, Talent.HASTY_RETREAT)
            if retreat > 0:
                turns = HASTY_RETREAT_BASE_TURNS + retreat
                add_buff(player.buffs, "haste", duration=turns, level=1, stack_mode="stack")
                add_buff(player.buffs, "invisibility", duration=turns, level=1, stack_mode="stack")

        player.pos.x, player.pos.y = tx, ty
        game._invalidate_fov_cache()
        game.add_event("MOVE", {"entity": player.id, "x": tx, "y": ty}, floor_id=player.floor_id)
        game.add_event("PLAY_SOUND", {"sound": "PUFF"}, floor_id=player.floor_id, source_player_id=player.id)

        if shadow_stepping:
            game.refund_hero_turn(player)
        else:
            game.spend_hero(player, ACTOR_TICK)


class DeathMarkArmorAbility(RogueArmorAbility):
    """Mark a visible enemy: it takes 25% more damage and cannot die for 5
    turns, then dies. A second cast in the same instant is cheaper with Double
    Mark."""

    base_cost = COST_DEATH_MARK

    def get_cost(self, player: Player) -> float:
        cost = super().get_cost(player)
        if player.has_buff(DOUBLE_MARK_TRACKER):
            cost *= DOUBLE_MARK_COST_FACTOR ** _pts(player, Talent.DOUBLE_MARK)
        return cost

    def can_use(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> Tuple[bool, Optional[str]]:
        guard = self._class_guard(player)
        if guard is not None:
            return False, guard
        if tx is None or ty is None:
            return False, "Target position required"
        floor = game._get_or_create_floor(player.floor_id)
        target = _find_target(game, player, floor, tx, ty)
        if target is None or not game._is_in_los(player.pos, target.pos, floor_id=player.floor_id):
            return False, "There is no one there to mark."
        if not factions_hostile(player.faction, target.faction):
            return False, "You can only mark enemies."
        charge_error = self._check_charge(player)
        if charge_error is not None:
            return False, charge_error
        return True, None

    def use(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> bool:
        cost_known = self.get_cost(player)
        ok, err = self.can_use(game, player, tx, ty)
        if not ok:
            return self.refuse(game, player, err)
        player.armor_charge -= cost_known
        floor = game._get_or_create_floor(player.floor_id)
        target = _find_target(game, player, floor, tx, ty)
        mark_for_death(target, player)
        game.add_event(
            "DEATH_MARK", {"player": player.id, "target": target.id}, floor_id=player.floor_id, source_player_id=player.id
        )
        game.add_event("PLAY_SOUND", {"sound": "MELD"}, floor_id=player.floor_id, player_id=player.id)
        game.refund_hero_turn(player)
        if remove_buff(player.buffs, DOUBLE_MARK_TRACKER) is None and _pts(player, Talent.DOUBLE_MARK) > 0:
            add_buff(player.buffs, DOUBLE_MARK_TRACKER, DOUBLE_MARK_WINDOW, level=1)
        return True

    def perform(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> None:
        """Unused: `use` marks the target itself."""


class ShadowCloneArmorAbility(RogueArmorAbility):
    """Summon a Shadow Clone ally beside the hero (and drop the hero's
    invisibility). Only one clone exists at a time."""

    base_cost = COST_SHADOW_CLONE

    def can_use(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> Tuple[bool, Optional[str]]:
        guard = self._class_guard(player)
        if guard is not None:
            return False, guard
        floor = game._get_or_create_floor(player.floor_id)
        if any(m.is_alive for m in _owned_mobs(floor, player.id, "shadow_clone")):
            return False, "Your shadow is already at your side."
        charge_error = self._check_charge(player)
        if charge_error is not None:
            return False, charge_error
        if self._spawn_points(floor, player) == []:
            return False, "There is no space to summon an ally."
        return True, None

    @staticmethod
    def _spawn_points(floor, player: Player) -> list:
        points = []
        for dx, dy in _NEIGHBOURS8:
            cx, cy = player.pos.x + dx, player.pos.y + dy
            if not (0 <= cx < floor.width and 0 <= cy < floor.height):
                continue
            if not floor.flags or not floor.flags.passable[cy][cx]:
                continue
            if any(m.is_alive and m.pos.x == cx and m.pos.y == cy for m in floor.mobs.values()):
                continue
            points.append((cx, cy))
        return points

    def perform(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> None:
        floor = game._get_or_create_floor(player.floor_id)
        spawn = random.choice(self._spawn_points(floor, player))

        perfect_copy = _pts(player, Talent.PERFECT_COPY)
        hp = SHADOW_CLONE_HP + round(PERFECT_COPY_RATIO * perfect_copy * (15 + 5 * player.level))

        damage_min, damage_max = SHADOW_CLONE_DAMAGE
        shadow_blade = _pts(player, Talent.SHADOW_BLADE)
        if shadow_blade > 0:
            weapon = player.belongings.weapon
            attack_delay = getattr(weapon, "attack_cooldown", 1.0) if weapon is not None else 1.0
            hero_avg_damage = (player.get_damage_min() + player.get_damage_max()) / 2
            bonus_dmg = round(SHADOW_BLADE_RATIO * shadow_blade * (hero_avg_damage / attack_delay))
            if bonus_dmg > 0:
                damage_min += bonus_dmg
                damage_max += bonus_dmg

        dr_min, dr_max = 0, 2
        cloned_armor = _pts(player, Talent.CLONED_ARMOR)
        if cloned_armor > 0:
            hero_avg_dr = (player.get_dr_min() + player.get_dr_max()) / 2
            bonus_dr = round(CLONED_ARMOR_RATIO * cloned_armor * hero_avg_dr)
            if bonus_dr > 0:
                dr_min += bonus_dr
                dr_max += bonus_dr

        clone = Mob(
            id=f"shadow_clone_{uuid.uuid4().hex[:8]}",
            name="Shadow Clone",
            type="shadow_clone",
            pos=Position(x=spawn[0], y=spawn[1]),
            hp=hp, max_hp=hp,
            attack=10, attack_skill=player.level + 9, defense=player.level + 4,
            defense_skill=player.level + 4,
            damage_min=damage_min, damage_max=damage_max,
            dr_min=dr_min, dr_max=dr_max,
            attack_cooldown=1.0,
            faction=player.faction,
        )
        clone.owner_id = player.id
        floor.mobs[clone.id] = clone
        game.add_event(
            "PLAY_SOUND", {"sound": "PUFF"}, floor_id=player.floor_id, source_player_id=player.id
        )
        game.add_event(
            "SHADOW_CLONE",
            {"player": player.id, "clone": clone.id, "x": spawn[0], "y": spawn[1]},
            floor_id=player.floor_id,
        )
        dispel_invisibility(player)
        game.spend_hero(player, ACTOR_TICK)


ROGUE_ARMOR_ABILITY_MAP: Dict[str, RogueArmorAbility] = {
    ArmorAbilityType.SMOKE_BOMB: SmokeBombArmorAbility(),
    ArmorAbilityType.DEATH_MARK: DeathMarkArmorAbility(),
    ArmorAbilityType.SHADOW_CLONE: ShadowCloneArmorAbility(),
}
