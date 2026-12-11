# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/buffs/Charm.java` for heroes and mobs.

The charmed character can't attack its charmer (`Char.isCharmedBy`); each hit
it takes cuts 5 turns off the charm (`Charm.recover`), except the hit that
applied it (`ignoreNextHit`); the charm ends when the charmer dies.
"""

from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.game.constants import BARRIER_SHIELD_PRIORITY

CHARM_DURATION = 10.0


def apply_charm(entity, charmer_id: str, duration: float, ignore_next_hit: bool = False) -> None:
    buff = add_buff(entity.buffs, "charm", duration=duration, level=1, source_id=charmer_id,
                    stack_mode="extend")
    if buff is not None:
        buff.source_id = charmer_id
        buff.state.ignore_next_hit = ignore_next_hit


def is_charmed_by(entity, other) -> bool:
    buff = get_buff(getattr(entity, "buffs", None) or [], "charm")
    return buff is not None and other is not None and buff.source_id == getattr(other, "id", None)


def charm_recover(entity) -> None:
    buff = get_buff(getattr(entity, "buffs", None) or [], "charm")
    if buff is None:
        return
    if buff.state.ignore_next_hit:
        buff.state.ignore_next_hit = False
        return
    buff.remaining -= 5.0
    if buff.remaining <= 0:
        remove_buff(entity.buffs, "charm")


def release_charms_of(charmer_id: str, entities) -> None:
    for ch in entities:
        buff = get_buff(getattr(ch, "buffs", None) or [], "charm")
        if buff is not None and buff.source_id == charmer_id:
            remove_buff(ch.buffs, "charm")


def set_barrier(entity, amount: int) -> None:
    """`Buff.affect(ch, Barrier.class).setShield(amount)`: raises the Barrier
    shield to `amount` if it is lower."""
    shield = entity.get_shield("barrier")
    if shield is None:
        entity.add_shield("barrier", amount, priority=BARRIER_SHIELD_PRIORITY, decay=0)
    elif shield.amount < amount:
        shield.amount = amount
        shield.partial = 0.0


def inc_barrier(entity, amount: int) -> None:
    """`Buff.affect(ch, Barrier.class).incShield(amount)`: adds to the Barrier
    shield and restarts its decay (an amount of 0 only postpones the decay)."""
    shield = entity.get_shield("barrier")
    if shield is None:
        shield = entity.add_shield("barrier", 0, priority=BARRIER_SHIELD_PRIORITY, decay=0)
    shield.amount += amount
    shield.partial = 0.0
