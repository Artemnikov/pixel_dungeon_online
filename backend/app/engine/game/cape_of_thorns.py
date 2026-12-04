# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `CapeOfThorns.Thorns`.

While inert, hits taken charge the cape by `damage * (0.5 + 0.05*level)`; a
full charge makes it radiate thorns for `10 + level` turns. While radiating,
each hit is cut by `NormalIntRange(0, damage)`, which an adjacent attacker
takes instead; deflected damage is the cape's exp (level up every
`(level+1)*5`).
"""

from app.engine.entities.base import chebyshev_distance, normal_int_range


def worn_cape(player):
    cape = player.belongings.artifact
    if cape is None or getattr(cape, "kind", "") != "cape_of_thorns":
        return None
    if not player.belongings.is_equipped(cape.id) or cape.cursed:
        return None
    return cape


def add_cape_charge(cape, amount: float) -> None:
    """Charge the inert cape; a full one starts radiating thorns."""
    cape.charge_partial += amount
    cape.charge = min(cape.charge_cap, int(cape.charge_partial))
    if cape.charge_partial >= cape.charge_cap:
        cape.charge = 0
        cape.charge_partial = 0.0
        cape.cooldown = 10 + cape.level


def charge_cape(cape, amount: float) -> None:
    """SPD `CapeOfThorns.charge(Hero, float)`: charging an inert cape."""
    if cape.cooldown == 0:
        add_cape_charge(cape, amount)


def thorns_proc(player, damage: int, attacker):
    """Returns (damage left, damage deflected onto the attacker)."""
    cape = worn_cape(player)
    if cape is None or damage <= 0:
        return damage, 0
    if cape.cooldown == 0:
        add_cape_charge(cape, damage * (0.5 + cape.level * 0.05))
    if cape.cooldown == 0:
        return damage, 0
    deflected = normal_int_range(0, damage)
    damage -= deflected
    hit_back = 0
    if attacker is not None and getattr(attacker, "pos", None) is not None \
            and chebyshev_distance(attacker.pos.x, attacker.pos.y, player.pos.x, player.pos.y) <= 1:
        hit_back = deflected
    cape.exp += deflected
    if cape.exp >= (cape.level + 1) * 5 and cape.level < cape.level_cap:
        cape.exp -= (cape.level + 1) * 5
        cape.level += 1
    return damage, hit_back


def thorns_turn(player) -> None:
    """Thorns.act: the radiating cooldown counts down each turn."""
    cape = worn_cape(player)
    if cape is not None and cape.cooldown > 0:
        cape.cooldown -= 1
