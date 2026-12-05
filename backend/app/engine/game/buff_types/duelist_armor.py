# Copyright (C) 2026 ArtemNikov
#
"""Buffs of the Duelist's armor abilities (actors/hero/abilities/duelist/*.java)."""

from dataclasses import dataclass

from app.engine.entities.base import chebyshev_distance
from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.entities.talent_enum import Talent
from app.engine.game.buff_types.rogue import CounterState
from app.engine.game.constants import (
    DUEL_DISTANCE,
    DUEL_DURATION,
    ELIMINATION_MATCH_TRACKER_DURATION,
    INVIGORATING_VICTORY_BASE,
    INVIGORATING_VICTORY_RETAINED,
)

DUEL_PARTICIPANT = "duel_participant"
SPECTATOR_FREEZE = "spectator_freeze"
ELIMINATION_MATCH_TRACKER = "elimination_match_tracker"
DIRECTED_POWER_TRACKER = "directed_power_tracker"
AFTERIMAGE_FADE = "afterimage_fade"
FEINT_CONFUSION = "feint_confusion"
ES_FURROW_COUNTER = "elemental_strike_furrow_counter"
ES_LUCKY_TRACKER = "elemental_strike_lucky_tracker"


def _pts(entity, talent: str) -> int:
    return entity.talents.points(talent)


@dataclass(slots=True)
class DuelState:
    left: int = DUEL_DURATION
    taken_dmg: int = 0


@register
class DuelParticipant(BuffType):
    """`Challenge.DuelParticipant`: ten turns of a 1v1 between the hero and
    her challenged foe (carried by both, the foe's pointing at the hero via
    `source_id`)."""

    key = DUEL_PARTICIPANT
    State = DuelState

    def player_turn(self, game, player, buff):
        buff.state.left -= 1
        if buff.state.left <= 0:
            end_duel(game, player, False, 0)
            return
        other = duel_target(game, player)
        if other is None:
            end_duel(game, player, False, 0)
        elif other.faction == player.faction:
            end_duel(game, player, True, 0)
        elif chebyshev_distance(player.pos.x, player.pos.y, other.pos.x, other.pos.y) > DUEL_DISTANCE:
            end_duel(game, player, False, 0)


def duel_target(game, player):
    """The foe `player` is dueling, if it is still there."""
    floor = game._get_or_create_floor(player.floor_id)
    for mob in floor.mobs.values():
        buff = get_buff(mob.buffs, DUEL_PARTICIPANT)
        if buff is not None and buff.source_id == player.id and mob.is_alive:
            return mob
    return None


def end_duel(game, hero, victory: bool, taken: int) -> None:
    """`DuelParticipant.detach`: a won duel heals the hero (Invigorating
    Victory: 30%/50%/65%/75% of the damage she took, plus 5 per point), her
    own end sets up Elimination Match, and the spectators wake."""
    floor = game._get_or_create_floor(hero.floor_id)
    if victory:
        points = _pts(hero, Talent.INVIGORATING_VICTORY)
        if points > 0:
            heal = round(taken * (1.0 - INVIGORATING_VICTORY_RETAINED ** points)) + INVIGORATING_VICTORY_BASE * points
            heal = min(heal, hero.get_total_max_hp() - hero.hp)
            if heal > 0:
                hero.hp += heal
                game.add_event("HEAL", {"target": hero.id, "amount": heal, "source": "invigorating_victory"},
                               floor_id=hero.floor_id)
    remove_buff(hero.buffs, DUEL_PARTICIPANT)
    if hero.is_alive and _pts(hero, Talent.ELIMINATION_MATCH) > 0:
        add_buff(hero.buffs, ELIMINATION_MATCH_TRACKER, ELIMINATION_MATCH_TRACKER_DURATION, stack_mode="extend")
    for ch in list(floor.mobs.values()):
        remove_buff(ch.buffs, SPECTATOR_FREEZE)
        buff = get_buff(ch.buffs, DUEL_PARTICIPANT)
        if buff is not None and buff.source_id == hero.id:
            remove_buff(ch.buffs, DUEL_PARTICIPANT)
    game.add_event("DUEL_END", {"player": hero.id, "reason": "target_killed" if victory else "expired"},
                   floor_id=hero.floor_id, source_player_id=hero.id)


def end_duel_of_dead_foe(game, mob) -> None:
    """The challenged foe died: `DuelParticipant.detach` on a dead target."""
    buff = get_buff(mob.buffs, DUEL_PARTICIPANT)
    if buff is None or not buff.source_id:
        return
    hero = game.players.get(buff.source_id)
    hero_buff = get_buff(hero.buffs, DUEL_PARTICIPANT) if hero is not None else None
    if hero_buff is not None:
        end_duel(game, hero, True, hero_buff.state.taken_dmg)


@register
class SpectatorFreeze(BuffType):
    """`Challenge.SpectatorFreeze`: everyone else stands still, invulnerable, for the duel."""

    key = SPECTATOR_FREEZE

    def incoming_damage(self, entity, buff, amount, split):
        return None


@register
class EliminationMatchTracker(BuffType):
    key = ELIMINATION_MATCH_TRACKER


@dataclass(slots=True)
class DirectedPowerState:
    ench_boost: float = 0.0


@register
class DirectedPowerTracker(BuffType):
    """`ElementalStrike.DirectedPowerTracker`: the strike's weapon enchantment procs harder."""

    key = DIRECTED_POWER_TRACKER
    State = DirectedPowerState

    def enchant_factor(self, attacker, buff, chance):
        return chance + buff.state.ench_boost


@register
class AfterimageFade(BuffType):
    """`Feint.AfterImage.act`: the afterimage fades just before the hero's next action."""

    key = AFTERIMAGE_FADE

    def expire_mob(self, game, mob, buff, floor, floor_id):
        if mob.is_alive:
            mob.is_alive = False
            floor.mobs.pop(mob.id, None)
            game.add_event("DEATH", {"target": mob.id}, floor_id=floor_id)
            return True
        return False


@register
class FeintConfusion(BuffType):
    """`Feint.AfterImage.FeintConfusion`: the foe that struck the afterimage loses its next action."""

    key = FEINT_CONFUSION


@register
class ElementalStrikeFurrowCounter(BuffType):
    """`ElementalStrike.ElementalStrikeFurrowCounter`: how much grass Blooming strikes have grown."""

    key = ES_FURROW_COUNTER
    State = CounterState


@register
class ElementalStrikeLuckyTracker(BuffType):
    """`ElementalStrike.ElementalStrikeLuckyTracker`: a foe that already dropped loot to a Lucky strike."""

    key = ES_LUCKY_TRACKER
