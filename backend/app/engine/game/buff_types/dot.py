# Copyright (C) 2026 ArtemNikov
#
"""Damage-over-time buffs (SPD Ooze / Burning / Poison / Corrosion `act()`).

`DamageOverTimeMixin._process_dots` runs `DOT_PHASES` in order; each phase
visits the floor's active heroes then its living mobs and calls the buff's
`dot_player` / `dot_mob` for the ones carrying it."""

from dataclasses import dataclass

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import is_immune, normal_int_range
from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.player import Player
from app.engine.game.constants import OOZE_TICK_INTERVAL
from app.engine.game.corrosion import corrosion_turn_damage
from app.engine.game.dot_death import finish_dot_kill
from app.engine.game.ooze import ooze_turn

DOT_PHASES = (("ooze",), ("burning",), ("poison", "corrosion"))

_TURN = 1.0 - 1e-9


@dataclass(slots=True)
class TurnClock:
    accum: float = 0.0


@dataclass(slots=True)
class OozeState:
    acted: bool = False
    cooldown: int = 0


@dataclass(slots=True)
class BurningState:
    accum: float = 0.0
    total_seconds: float = 0.0


@dataclass(slots=True)
class CorrosionState:
    accum: float = 0.0
    damage: float = 0.0


class DamageOverTime(BuffType):
    """Per-floor DoT step; the same rule for heroes and mobs unless a
    subclass splits it."""

    def dot_player(self, game, entity, buff, floor, floor_id) -> None:
        self.dot(game, entity, buff, floor, floor_id)

    def dot_mob(self, game, entity, buff, floor, floor_id) -> None:
        self.dot(game, entity, buff, floor, floor_id)

    def dot(self, game, entity, buff, floor, floor_id) -> None:
        pass


@register
class Ooze(DamageOverTime):
    key = "ooze"
    State = OozeState

    def dot(self, game, entity, buff, floor, floor_id):
        """SPD `Ooze.act()` once per turn (see game/ooze.py)."""
        state = buff.state
        state.cooldown -= game.sim_ticks
        if state.cooldown > 0:
            return
        state.cooldown += OOZE_TICK_INTERVAL
        dmg = ooze_turn(entity, floor, game.scaling_depth(floor_id))
        if dmg <= 0:
            return
        taken = entity.take_damage(dmg)
        game.add_event("DAMAGE", {"target": entity.id, "amount": taken if isinstance(taken, int) else dmg,
                                  "ooze": True}, floor_id=floor_id)
        if not isinstance(entity, Player) and not entity.is_alive:
            finish_dot_kill(game, entity, floor_id)


@register
class Burning(DamageOverTime):
    key = "burning"
    state_effect = "burning"
    State = BurningState

    @staticmethod
    def _turn(game, entity, buff, floor) -> bool:
        """Water douses it; otherwise True once a whole turn has burned."""
        if floor.grid[entity.pos.y][entity.pos.x] == TileType.FLOOR_WATER:
            entity.remove_buff("burning")
            return False
        state = buff.state
        state.accum += game.sim_unit
        if state.accum < _TURN:
            return False
        state.accum = 0.0
        return True

    @staticmethod
    def _damage(game, floor_id) -> int:
        return normal_int_range(1, 3 + game.scaling_depth(floor_id) // 4)

    def dot_player(self, game, player, buff, floor, floor_id):
        if not self._turn(game, player, buff, floor):
            return
        player.remove_buff("chill")
        dmg = self._damage(game, player.floor_id)
        player.take_damage(dmg)
        game.add_event("DAMAGE", {"target": player.id, "amount": dmg, "burning": True}, floor_id=floor_id)
        game._ignite_floor_if_flammable(player, floor, floor_id)
        game._burn_player_inventory(player, buff.state, floor_id)

    def dot_mob(self, game, mob, buff, floor, floor_id):
        if not self._turn(game, mob, buff, floor):
            return
        if is_immune(mob, "burning"):
            mob.remove_buff("burning")
            game._ignite_floor_if_flammable(mob, floor, floor_id)
            return
        dmg = self._damage(game, floor_id)
        hurt = getattr(mob, "take_burning_damage", None) or mob.take_damage
        taken = hurt(dmg)
        game.add_event("DAMAGE", {"target": mob.id, "amount": taken if isinstance(taken, int) else dmg,
                                  "burning": True}, floor_id=floor_id)
        game._ignite_floor_if_flammable(mob, floor, floor_id)
        if mob.hp <= 0 or not mob.is_alive:
            finish_dot_kill(game, mob, floor_id)


class _TurnDot(DamageOverTime):
    """Poison / Corrosion: once per whole turn, unless immune."""
    State = TurnClock
    event_flag = ""

    def dot(self, game, entity, buff, floor, floor_id):
        state = buff.state
        state.accum += game.sim_unit
        if state.accum < _TURN:
            return
        state.accum = 0.0
        if is_immune(entity, self.key):
            entity.remove_buff(self.key)
            return
        actual = entity.take_damage(self.turn_damage(game, entity, buff, floor_id))
        game.add_event("DAMAGE", {"target": entity.id, "amount": actual, self.event_flag: True},
                       floor_id=floor_id)
        if not isinstance(entity, Player) and not entity.is_alive:
            finish_dot_kill(game, entity, floor_id)

    def turn_damage(self, game, entity, buff, floor_id) -> int:
        raise NotImplementedError


@register
class Poison(_TurnDot):
    key = "poison"
    aliases = ("poisoned",)
    state_effect = "poisoned"
    event_flag = "poison_dot"

    def turn_damage(self, game, entity, buff, floor_id):
        """Poison.act: (int)(left / 3) + 1, with `left` counted before this
        turn's decrement."""
        return int((buff.remaining + 1.0) / 3) + 1


@register
class Corrosion(_TurnDot):
    key = "corrosion"
    State = CorrosionState
    event_flag = "corrosion_dot"

    def turn_damage(self, game, entity, buff, floor_id):
        return corrosion_turn_damage(buff, game.scaling_depth(floor_id))
