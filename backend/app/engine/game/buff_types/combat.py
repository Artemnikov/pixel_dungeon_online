# Copyright (C) 2026 ArtemNikov
#
"""Buffs that scale `Char.hit()` accuracy/evasion and `Char.attack()`
damage. Each hook truncates like the step it replaces, in priority order."""

from app.engine.entities import degrade
from app.engine.entities.buff_type import BuffType, register
from app.engine.systems import combat as C


@register
class Hex(BuffType):
    key = "hex"

    def accuracy(self, attacker, buff, acc, ranged):
        return int(acc * C.HEX_ACCURACY_MULTIPLIER)

    def evasion(self, defender, buff, ev, ranged):
        return int(ev * C.HEX_DEFENSE_MULTIPLIER)


class _MeleeAccuracy(BuffType):
    """Accuracy scaling the port applies to melee strikes only."""
    factor = 1.0

    def accuracy(self, attacker, buff, acc, ranged):
        return acc if ranged else int(acc * self.factor)


@register
class Daze(_MeleeAccuracy):
    key = "daze"
    state_effect = "daze"
    hook_priority = {"accuracy": 1}
    factor = C.DAZE_ACCURACY_MULTIPLIER


@register
class SwordDance(_MeleeAccuracy):
    key = "sword_dance"
    hook_priority = {"accuracy": 2}
    factor = 1.5


@register
class DefensiveStance(BuffType):
    key = "defensive_stance"
    hook_priority = {"evasion": 1}

    def evasion(self, defender, buff, ev, ranged):
        return ev if ranged else int(ev * 3.0)


@register
class Weakness(BuffType):
    key = "weakness"

    def damage_roll(self, attacker, buff, dmg, defender):
        return round(dmg * C.WEAKNESS_DAMAGE_MULTIPLIER)


@register
class Bless(BuffType):
    key = "bless"
    state_effect = "hearts"
    hook_priority = {"damage_roll": 1}

    def damage_roll(self, attacker, buff, dmg, defender):
        if getattr(defender, "faction", None) == "enemy":
            return round(dmg * C.BLESS_DAMAGE_MULTIPLIER)
        return dmg


@register
class HolyWard(BuffType):
    key = "holy_ward"

    def dr_bonus(self, defender, buff):
        return buff.level if buff.level > 0 else 1


@register
class Vulnerable(BuffType):
    """Vulnerable: attacks on the target deal 33% more damage after armor."""
    key = "vulnerable"

    def post_armor_mult(self, defender, buff, dmg):
        return int(dmg * C.VULNERABLE_DAMAGE_MULTIPLIER)


@register
class Degrade(BuffType):
    """Degrade: items the hero carries have a reduced level (SPD `Item.buffedLvl`)."""
    key = "degrade"

    def on_attach(self, entity, buff):
        if hasattr(entity, "belongings"):
            degrade.track(entity)
            entity.update_ht()

    def on_detach(self, entity, buff):
        degrade.untrack(entity)
        if hasattr(entity, "belongings"):
            entity.update_ht()


class _RingBuffedLevel(BuffType):
    """A hero buff that changes rings' buffed level, so `Hero.updateHT(false)` follows it."""

    def on_attach(self, entity, buff):
        if hasattr(entity, "belongings"):
            entity.update_ht()

    def on_detach(self, entity, buff):
        if hasattr(entity, "belongings"):
            entity.update_ht()


@register
class MagicImmune(_RingBuffedLevel):
    key = "magic_immune"


@register
class EnhancedRings(_RingBuffedLevel):
    key = "enhanced_rings"


@register
class SpiritForm(BuffType):
    """`SpiritForm.SpiritFormBuff`: a borrowed Ring of Might moves the hero's HT."""
    key = "spirit_form"

    @staticmethod
    def _lends_might(buff) -> bool:
        from app.engine.entities.rings.rings import ring_buff_class_for_kind
        return bool(buff.source_id) and ring_buff_class_for_kind(buff.source_id) == "might"

    def on_attach(self, entity, buff):
        if hasattr(entity, "belongings") and self._lends_might(buff):
            entity.update_ht()

    def on_detach(self, entity, buff):
        if hasattr(entity, "belongings") and self._lends_might(buff):
            entity.update_ht()
