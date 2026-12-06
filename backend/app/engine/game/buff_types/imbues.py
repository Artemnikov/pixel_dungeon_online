# Copyright (C) 2026 ArtemNikov
#
"""Elemental imbues (SPD FrostImbue / FireImbue / ToxicImbue): an immunity
set, the opposing buffs they clear on attach, and their on-hit proc."""

import random

from app.engine.entities.buff_type import BuffType, register


@register
class FrostImbue(BuffType):
    key = "frost_imbue"
    cleanses = ("frost", "chill")
    immunities = ("frost", "chill")

    def attack_proc(self, attacker, buff, defender, damage, add_event=None, **kwargs):
        if damage > 0 and hasattr(defender, "add_buff"):
            defender.add_buff("chill", duration=3.0, level=1, stack_mode="extend")
            if add_event:
                pos = getattr(defender, "pos", None)
                x = getattr(pos, "x", 0) if pos else 0
                y = getattr(pos, "y", 0) if pos else 0
                add_event("PLAY_SOUND", {"sound": "FREEZE", "x": x, "y": y},
                          floor_id=getattr(attacker, "floor_id", 0))


@register
class FireImbue(BuffType):
    key = "fire_imbue"
    cleanses = ("chill", "frost")
    immunities = ("burning",)

    def attack_proc(self, attacker, buff, defender, damage, add_event=None, **kwargs):
        if hasattr(defender, "add_buff") and random.randint(0, 1) == 0:
            defender.add_buff("burning", duration=8.0, level=1, stack_mode="extend")
            from app.engine.game.dot_death import tag_dot_source
            tag_dot_source(defender, attacker.id, "burning")


@register
class ToxicImbue(BuffType):
    key = "toxic_imbue"
    cleanses = ("poison",)
    immunities = ("poison", "toxic_gas")

    def attack_proc(self, attacker, buff, defender, damage, add_event=None, **kwargs):
        if damage > 0 and hasattr(defender, "add_buff"):
            defender.add_buff("poison", duration=3.0, level=1, stack_mode="extend")
            from app.engine.game.dot_death import tag_dot_source
            tag_dot_source(defender, attacker.id, "poison")
