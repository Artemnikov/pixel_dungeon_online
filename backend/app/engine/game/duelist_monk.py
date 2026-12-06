# Copyright (C) 2026 ArtemNikov
#
"""The Monk's abilities, spent from `MonkEnergy` (actors/buffs/MonkEnergy.java
`MonkAbility`): Flurry of Blows, Focus, Dash, Dragon Kick and Meditate.

`use` returns False when an ability is refused, which costs no energy and no
time."""
from __future__ import annotations

from typing import Dict, Optional

from app.engine.entities.buffs import add_buff, has_buff, remove_buff
from app.engine.game.throw_char import throw_past
from app.engine.game.buff_types.duelist import (
    FLURRY_COOLDOWN_TRACKER,
    FLURRY_EMPOWER_TRACKER,
    FOCUS,
    MEDITATE_RECHARGE_DELAY,
    MEDITATE_RESISTANCE,
    UNARMED_ABILITY_TRACKER,
    abilities_empowered,
    ability_used,
    monk_energy_value,
)
from app.engine.game.constants import (
    MONK_DASH_EMPOWERED_BONUS,
    MONK_DASH_RANGE,
    MONK_DRAGON_KICK_DAMAGE,
    MONK_DRAGON_KICK_EMPOWERED_DAMAGE,
    MONK_DRAGON_KICK_KNOCKBACK,
    MONK_ENERGY_COSTS,
    MONK_FLURRY_DAMAGE,
    MONK_FLURRY_STRIKES,
    MONK_MEDITATE_TURNS,
    PERMANENT_BUFF_DURATION,
)
from app.engine.game.duelist_weapon_skills import (
    NO_TARGET,
    OCCUPIED,
    TARGET_RANGE,
    _floor,
    _refuse,
    _relocate,
    _spend,
    can_attack,
    clear_line,
    find_enemy,
    hero_attack,
)
from app.engine.game.buff_types.warrior import java_round


class MonkAbility:
    """One command of the Monk's `MonkEnergy.MonkAbility` family."""

    id = "ability"
    targeted = False

    @property
    def base_cost(self) -> int:
        return MONK_ENERGY_COSTS[self.id]

    def energy_cost(self, player) -> int:
        return self.base_cost

    def requires_target(self) -> bool:
        return self.targeted

    def usable(self, player) -> bool:
        return monk_energy_value(player) >= self.energy_cost(player)

    def use(self, game, player, tx: Optional[int], ty: Optional[int]) -> bool:
        raise NotImplementedError

    def _enemy_in_reach(self, game, player, floor, tx, ty):
        enemy = find_enemy(game, floor, player, tx, ty)
        if enemy is None:
            return None, NO_TARGET
        if not can_attack(game, floor, player, None, enemy):
            return None, TARGET_RANGE
        return enemy, None


class FlurryOfBlowsAbility(MonkAbility):
    """1 energy: two unarmed strikes that ignore armor; empowered, they proc the wielded weapon's enchantment."""

    id = "flurry"
    targeted = True

    def usable(self, player) -> bool:
        return super().usable(player) and not has_buff(player.buffs, FLURRY_COOLDOWN_TRACKER)

    def use(self, game, player, tx, ty) -> bool:
        floor = _floor(game, player)
        if find_enemy(game, floor, player, tx, ty) is None:
            return _refuse(game, player, NO_TARGET)
        empowered = abilities_empowered(player)
        if empowered:
            add_buff(player.buffs, FLURRY_EMPOWER_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")
        add_buff(player.buffs, UNARMED_ABILITY_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")
        enemy = find_enemy(game, floor, player, tx, ty)
        try:
            if not can_attack(game, floor, player, None, enemy):
                return _refuse(game, player, TARGET_RANGE)
            total = 0
            for _ in range(MONK_FLURRY_STRIKES):
                if not enemy.is_alive:
                    break
                total += hero_attack(game, player, floor, enemy, None, MONK_FLURRY_DAMAGE, 0, hit_sound=False).get("damage", 0)
                if not enemy.is_alive:
                    game._finish_kill(player, enemy, floor, player.floor_id)
            _spend(game, player, 0.0)
        finally:
            remove_buff(player.buffs, UNARMED_ABILITY_TRACKER)
            remove_buff(player.buffs, FLURRY_EMPOWER_TRACKER)
        ability_used(player, self.energy_cost(player))
        add_buff(player.buffs, FLURRY_COOLDOWN_TRACKER, 1.0, stack_mode="extend")
        game.add_event("FLURRY_OF_BLOWS", {"player": player.id, "target": enemy.id, "damage": total,
                                           "empowered": empowered},
                       floor_id=player.floor_id, source_player_id=player.id)
        return True


class FocusAbility(MonkAbility):
    """2 energy: the next attack on the hero misses. Empowered, it takes no time."""

    id = "focus"

    def usable(self, player) -> bool:
        return super().usable(player) and not has_buff(player.buffs, FOCUS)

    def use(self, game, player, tx, ty) -> bool:
        add_buff(player.buffs, FOCUS, PERMANENT_BUFF_DURATION, stack_mode="extend")
        empowered = abilities_empowered(player)
        _spend(game, player, 0.0 if empowered else 1.0)
        ability_used(player, self.energy_cost(player))
        game.add_event("MONK_FOCUS", {"player": player.id, "empowered": empowered},
                       floor_id=player.floor_id, source_player_id=player.id)
        return True


class DashAbility(MonkAbility):
    """3 energy: leap up to 4 cells (8 empowered) to a free cell in a clear line; takes no time."""

    id = "dash"
    targeted = True

    def use(self, game, player, tx, ty) -> bool:
        if tx is None or ty is None:
            return False
        floor = _floor(game, player)
        empowered = abilities_empowered(player)
        reach = MONK_DASH_RANGE + (MONK_DASH_EMPOWERED_BONUS if empowered else 0)
        if has_buff(player.buffs, "roots"):
            return _refuse(game, player, TARGET_RANGE)
        if max(abs(tx - player.pos.x), abs(ty - player.pos.y)) > reach or not (0 <= tx < floor.width and 0 <= ty < floor.height):
            return _refuse(game, player, TARGET_RANGE)
        if game._entity_at(floor, player.floor_id, tx, ty, exclude_id=player.id) is not None:
            return _refuse(game, player, OCCUPIED)
        flags = floor.flags
        if (flags is not None and flags.solid[ty][tx] and not flags.passable[ty][tx]) or not clear_line(game, floor, player, tx, ty):
            return _refuse(game, player, TARGET_RANGE)
        game.add_event("PLAY_SOUND", {"sound": "MISS", "rate": 1.0}, floor_id=player.floor_id, source_player_id=player.id)
        _relocate(game, player, floor, tx, ty)
        _spend(game, player, 0.0)
        ability_used(player, self.energy_cost(player))
        game.add_event("MONK_DASH", {"player": player.id, "x": tx, "y": ty, "empowered": empowered},
                       floor_id=player.floor_id, source_player_id=player.id)
        return True


class DragonKickAbility(MonkAbility):
    """4 energy: a 6x (9x empowered) unarmed kick that flings the foe back and paralyses it; empowered, it flings every adjacent enemy."""

    id = "dragon_kick"
    targeted = True

    def use(self, game, player, tx, ty) -> bool:
        floor = _floor(game, player)
        if find_enemy(game, floor, player, tx, ty) is None:
            return _refuse(game, player, NO_TARGET)
        add_buff(player.buffs, UNARMED_ABILITY_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")
        enemy = find_enemy(game, floor, player, tx, ty)
        empowered = abilities_empowered(player)
        try:
            if not can_attack(game, floor, player, None, enemy):
                return _refuse(game, player, TARGET_RANGE)
            old_pos = (enemy.pos.x, enemy.pos.y)
            hero_attack(game, player, floor, enemy, None,
                        MONK_DRAGON_KICK_EMPOWERED_DAMAGE if empowered else MONK_DRAGON_KICK_DAMAGE, 0)
            if not enemy.is_alive:
                game._finish_kill(player, enemy, floor, player.floor_id)
            elif (enemy.pos.x, enemy.pos.y) == old_pos:
                self._fling(game, player, floor, enemy, enemy)
            _spend(game, player, player.get_attack_delay())
        finally:
            remove_buff(player.buffs, UNARMED_ABILITY_TRACKER)
        ability_used(player, self.energy_cost(player))
        if empowered:
            for ch in self._adjacent_enemies(game, player, floor, enemy):
                self._fling(game, player, floor, ch, enemy)
        game.add_event("DRAGON_KICK", {"player": player.id, "hit_count": 1, "empowered": empowered},
                       floor_id=player.floor_id, source_player_id=player.id)
        return True

    @staticmethod
    def _adjacent_enemies(game, player, floor, kicked):
        others = list(floor.mobs.values()) + [p for p in game._players_on_floor(player.floor_id) if p is not player]
        return [ch for ch in others if ch is not kicked and ch.is_alive and ch.faction != player.faction
                and max(abs(ch.pos.x - player.pos.x), abs(ch.pos.y - player.pos.y)) == 1]

    @staticmethod
    def _fling(game, player, floor, ch, kicked) -> None:
        """`DragonKick`: throw along the line past `ch`, then paralyse it for the trajectory's length.
        As in SPD, the empowered fling of the others checks whether the kicked foe is still active."""
        trajectory = throw_past(game, floor, player.floor_id, ch, (player.pos.x, player.pos.y),
                                MONK_DRAGON_KICK_KNOCKBACK, True, False, game.add_event)
        if trajectory.dist > 0 and kicked.is_alive:
            add_buff(ch.buffs, "paralysis", float(min(MONK_DRAGON_KICK_KNOCKBACK, trajectory.dist)), level=1,
                     stack_mode="extend")


class MeditateAbility(MonkAbility):
    """5 energy: five turns of rest that cleanse debuffs and recharge wands and artifacts; empowered, it heals and shields too."""

    id = "meditate"

    def use(self, game, player, tx, ty) -> bool:
        from app.engine.game.cleanse import negative_buff_types

        negative = negative_buff_types()
        player.cleanse([b.type for b in player.buffs if b.type in negative])
        game.add_event("PLAY_ANIMATION", {"player": player.id, "animation": "operate"}, floor_id=player.floor_id)
        empowered = abilities_empowered(player)
        healed = 0
        if empowered:
            healed = java_round((player.get_total_max_hp() - player.hp) / MONK_MEDITATE_TURNS)
            if healed > 0:
                player.set_heal(float(healed), 0.0, 1.0)
            add_buff(player.buffs, MEDITATE_RESISTANCE, float(MONK_MEDITATE_TURNS), stack_mode="extend")
        add_buff(player.buffs, MEDITATE_RECHARGE_DELAY, float(MONK_MEDITATE_TURNS - 1), stack_mode="extend")
        _spend(game, player, float(MONK_MEDITATE_TURNS))
        ability_used(player, self.energy_cost(player))
        game.add_event("MONK_MEDITATE", {"player": player.id, "healed": healed, "empowered": empowered},
                       floor_id=player.floor_id, source_player_id=player.id)
        return True


MONK_ABILITY_MAP: Dict[str, MonkAbility] = {
    "flurry": FlurryOfBlowsAbility(),
    "focus": FocusAbility(),
    "dash": DashAbility(),
    "dragon_kick": DragonKickAbility(),
    "meditate": MeditateAbility(),
}


def get_monk_ability(ability_id: str) -> Optional[MonkAbility]:
    return MONK_ABILITY_MAP.get(ability_id)
