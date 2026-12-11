# Copyright (C) 2026 ArtemNikov
#
"""Cleric buffs (`items/artifacts/HolyTome.java` and `actors/hero/spells/`)."""


from dataclasses import dataclass
from typing import Any

from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import add_buff
from app.engine.entities.rings.rings import energy_artifact_multiplier
from app.engine.game.constants import (
    PERMANENT_BUFF_DURATION,
    TOME_RECHARGE_BASE_TURNS,
    TOME_RECHARGE_LEVEL_THRESHOLD,
)
from app.engine.game.locked_floor import regen_on

TOME_RECHARGE = "tome_recharge"
GUIDING_LIGHT_PRIEST_COOLDOWN = "guiding_light_priest_cooldown"


@register
class TomeRecharge(BuffType):
    """`HolyTome.TomeRecharge`: the tome charges slower the fuller it is, and
    unequipped only with Light Reading."""

    key = TOME_RECHARGE

    def player_turn(self, game, player, buff):
        tome = player.get_holy_tome()
        if tome is None:
            return
        if tome.charge < tome.charge_cap and not tome.cursed and not player.has_buff("magic_immune"):
            if regen_on(player):
                missing = float(tome.charge_cap - tome.charge)
                if tome.level > TOME_RECHARGE_LEVEL_THRESHOLD:
                    missing += 5 * (tome.level - TOME_RECHARGE_LEVEL_THRESHOLD) / 3.0
                turns = (TOME_RECHARGE_BASE_TURNS - missing) / energy_artifact_multiplier(player)
                gain = 1.0 / turns
                if not player.belongings.is_equipped(tome.id):
                    gain *= player.talents.fold("unequipped_recharge", 0.0, tome)
                tome.partial_charge += gain
            while tome.partial_charge >= 1:
                tome.charge += 1
                tome.partial_charge -= 1
                if tome.charge == tome.charge_cap:
                    tome.partial_charge = 0.0
        else:
            tome.partial_charge = 0.0


def ensure_tome_recharge(player) -> None:
    """`Artifact.activate`: a hero carrying a tome has its recharge buff."""
    if not player.has_buff(TOME_RECHARGE) and player.get_holy_tome() is not None:
        add_buff(player.buffs, TOME_RECHARGE, PERMANENT_BUFF_DURATION)


@register
class GuidingLightPriestCooldown(BuffType):
    """`GuidingLight.GuidingLightPriestCooldown`: a Priest's free Guiding Light is spent."""

    key = GUIDING_LIGHT_PRIEST_COOLDOWN


USED_ITEM_TRACKER = "used_item_tracker"


@dataclass(slots=True)
class UsedItemState:
    item: Any = None


@register
class UsedItemTracker(BuffType):
    """`RecallInscription.UsedItemTracker`: the last scroll or runestone used, for Recall Inscription."""

    key = USED_ITEM_TRACKER
    State = UsedItemState
