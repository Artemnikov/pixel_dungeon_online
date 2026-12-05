# Copyright (C) 2026 ArtemNikov
#
"""Huntress armor abilities (Spectral Blades and Spirit Hawk live in their own
modules). Port of SPD `NaturesPower`: for 8 turns the
huntress moves `2 + 0.25*GrowingPower` times as fast and shoots her spirit
bow faster; Nature's Wrath may bloom a harmful plant on each bow hit, and
Wild Momentum extends the buff (twice at most) on bow kills."""

import random
from typing import Any, Dict, Optional

from app.engine.entities.player import Player
from app.engine.entities.subclasses import ArmorAbilityType
from app.engine.game.huntress_ability_base import HuntressArmorAbility
from app.engine.game.spectral_blades import SpectralBladesArmorAbility
from app.engine.game.spirit_hawk import SpiritHawkArmorAbility

NATURES_POWER_DURATION = 8.0
NATURES_POWER_COST = 35
_HARMFUL_PLANTS = ("blindweed", "firebloom", "icecap", "sorrowmoss", "stormvine")


class NaturesPowerArmorAbility(HuntressArmorAbility):
    base_cost = NATURES_POWER_COST

    def perform(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> None:
        buff = player.add_buff("natures_power", duration=NATURES_POWER_DURATION, level=1, stack_mode="extend")
        if buff is not None:
            buff.state.extensions = 2
        game.add_event("PLAY_SOUND", {"sound": "CHARGEUP"}, floor_id=player.floor_id)
        from app.engine.systems.combat import _dispel_stealth
        _dispel_stealth(player)


def natures_power_speed(player) -> float:
    """Hero.speed: `2 + 0.25 * GrowingPower` while Nature's Power lasts."""
    return 2.0 + 0.25 * player.talent_info.level("growing_power")


def natures_power_bow_bonus(player) -> float:
    """SpiritBow.speedMultiplier: `+(8 + GrowingPower) / 24`."""
    return (8 + player.talent_info.level("growing_power")) / 24.0


def natures_power_bow_proc(game, player, defender, floor) -> None:
    """SpiritBow.proc with Nature's Power (non-sniper shots)."""
    if random.randint(0, 11) < player.talent_info.level("natures_wrath"):
        from app.engine.game.terrain_effects import PLANT_REGISTRY
        name = random.choice(_HARMFUL_PLANTS)
        effect = PLANT_REGISTRY.get(name)
        if effect is not None:
            effect.activate(floor, (defender.pos.x, defender.pos.y), {"plant_type": name}, defender,
                            players=list(game._players_on_floor(player.floor_id)))
    if not defender.is_alive:
        wild = player.talent_info.level("wild_momentum")
        buff = player.get_buff("natures_power")
        if buff is not None and wild > 0 and buff.state.extensions > 0:
            buff.remaining += wild
            buff.state.extensions -= 1


HUNTRESS_ARMOR_ABILITY_MAP: Dict[str, HuntressArmorAbility] = {
    ArmorAbilityType.SPECTRAL_BLADES: SpectralBladesArmorAbility(),
    ArmorAbilityType.NATURES_POWER: NaturesPowerArmorAbility(),
    ArmorAbilityType.SPIRIT_HAWK: SpiritHawkArmorAbility(),
}
