# Copyright (C) 2026 ArtemNikov
#
"""SPD darts (`items/weapon/missiles/darts/*.java`): the plain Dart and the twelve seed-tipped darts.

What a tipped dart does on a hit lives in `app.engine.game.dart_effects`; a
dart's stats under a wielded Crossbow in `app.engine.game.darts`."""

from __future__ import annotations

from typing import ClassVar, Dict, List, Literal, Optional, Type, TYPE_CHECKING

from app.engine.entities.base import Action
from app.engine.entities.items.equip import MissileWeapon
from app.engine.game.constants import (
    DART_BASE_MAX,
    DART_BASE_MIN,
    DART_DEFAULT_QUANTITY,
    TIPPED_DART_BASE_USES,
    TIPPED_DART_TIER,
    TIPPED_DART_VALUE,
)

if TYPE_CHECKING:
    from app.engine.entities.player import Player


class Dart(MissileWeapon):
    kind: Literal["dart"] = "dart"
    name: str = "Dart"
    tier: int = 1
    quantity: int = DART_DEFAULT_QUANTITY
    level_known: bool = True
    cursed_known: bool = True
    hit_sound: str = "HIT_ARROW"
    hit_sound_pitch: float = 1.3
    allied_effect: ClassVar[bool] = False
    DESC: ClassVar[str] = "These simple shafts of spike-tipped wood are weighted to fly true and sting their prey with a flick of the wrist. They can be tipped with seeds to gain bonus effects when thrown."
    UNLIMITED_USES: ClassVar[str] = "Due to their simple construction darts will effectively last forever."

    def actions(self, player: Optional["Player"] = None) -> List[str]:
        return [Action.THROW, Action.DROP, Action.TIP]

    def dmg_min(self, lvl: int = 0) -> int:
        return DART_BASE_MIN + lvl

    def dmg_max(self, lvl: int = 0) -> int:
        return DART_BASE_MAX + 2 * lvl

    def is_upgradable(self) -> bool:
        return False

    def is_identified(self) -> bool:
        return True

    def value(self, identified: bool = False) -> int:
        return round(super().value() / 2)

    def _info_lines(self, player: Optional["Player"] = None) -> List[str]:
        from app.engine.game.darts import dart_info_lines
        return dart_info_lines(self, player)


class TippedDart(Dart):
    """A dart tipped with a seed: one effect per use, then the tip wears off and a plain dart remains."""

    kind: Literal["tipped_dart"] = "tipped_dart"
    name: str = "Tipped Dart"
    tier: int = TIPPED_DART_TIER
    tipped: ClassVar[bool] = True
    seed: ClassVar[str] = ""
    UNLIMITED_USES: ClassVar[str] = "But these are of such high quality that they will effectively last forever."

    def actions(self, player: Optional["Player"] = None) -> List[str]:
        return [Action.THROW, Action.DROP, Action.CLEAN]

    def base_uses(self) -> float:
        return TIPPED_DART_BASE_USES

    def value(self, identified: bool = False) -> int:
        return round(TIPPED_DART_VALUE * self.quantity)

    def merge(self, other: "TippedDart") -> "TippedDart":
        """`TippedDart.merge`: tips lost to the merged durability come back as plain darts."""
        from app.engine.game.darts import note_lost_darts
        total = self.quantity + other.quantity
        super().merge(other)
        note_lost_darts(total - self.quantity)
        return self


class RotDart(TippedDart):
    kind: Literal["rot_dart"] = "rot_dart"
    name: str = "Rot Dart"
    seed: ClassVar[str] = "rotberry"
    DESC: ClassVar[str] = "These wicked darts are tipped with an acidic rotberry-based compound, which will aggressively eat through anything the dart comes into contact with. Powerful foes will resist most of the effect, but the corrosion is strong enough to easily kill most standard enemies. These last longer than other tipped darts, but their durability cannot be boosted."


class IncendiaryDart(TippedDart):
    kind: Literal["incendiary_dart"] = "incendiary_dart"
    name: str = "Incendiary Dart"
    seed: ClassVar[str] = "firebloom"
    DESC: ClassVar[str] = "These darts are tipped with a firebloom-based compound which will burst into brilliant flames on impact."


class AdrenalineDart(TippedDart):
    kind: Literal["adrenaline_dart"] = "adrenaline_dart"
    name: str = "Adrenaline Dart"
    seed: ClassVar[str] = "swiftthistle"
    allied_effect: ClassVar[bool] = True
    DESC: ClassVar[str] = "These darts are tipped with a swiftthistle-based compound which will boost the movement and attack speed of allies, or briefly lower the movement speed of enemies. The dart itself is still harmful to enemies, but will not harm allies."


class HealingDart(TippedDart):
    kind: Literal["healing_dart"] = "healing_dart"
    name: str = "Healing Dart"
    seed: ClassVar[str] = "sungrass"
    allied_effect: ClassVar[bool] = True
    DESC: ClassVar[str] = "These darts are tipped with a sungrass-based compound which grants a burst of healing to their target. The dart itself is still harmful to enemies, but will not harm allies."


class ChillingDart(TippedDart):
    kind: Literal["chilling_dart"] = "chilling_dart"
    name: str = "Chilling Dart"
    seed: ClassVar[str] = "icecap"
    DESC: ClassVar[str] = "These darts are tipped with an icecap-based compound which will significantly chill their target."


class ShockingDart(TippedDart):
    kind: Literal["shocking_dart"] = "shocking_dart"
    name: str = "Shocking Dart"
    seed: ClassVar[str] = "stormvine"
    DESC: ClassVar[str] = "These darts are tipped with a stormvine-based compound which will deliver a nasty shock to their target."


class PoisonDart(TippedDart):
    kind: Literal["poison_dart"] = "poison_dart"
    name: str = "Poison Dart"
    seed: ClassVar[str] = "sorrowmoss"
    DESC: ClassVar[str] = "These darts are tipped with a sorrowmoss-based compound which will poison their target."


class CleansingDart(TippedDart):
    kind: Literal["cleansing_dart"] = "cleansing_dart"
    name: str = "Cleansing Dart"
    seed: ClassVar[str] = "mageroyal"
    allied_effect: ClassVar[bool] = True
    DESC: ClassVar[str] = "These darts are tipped with a mageroyal-based compound which will temporarily make allies immune to all negative effects, or will cleanse positive effects from enemies. Enemies may even briefly forget that they are attacking or fleeing from you. The dart itself is still harmful to enemies, but will not harm allies."


class ParalyticDart(TippedDart):
    kind: Literal["paralytic_dart"] = "paralytic_dart"
    name: str = "Paralytic Dart"
    seed: ClassVar[str] = "earthroot"
    DESC: ClassVar[str] = "These darts are tipped with an earthroot-based compound which will paralyze their target for a short time."


class HolyDart(TippedDart):
    kind: Literal["holy_dart"] = "holy_dart"
    name: str = "Holy Dart"
    seed: ClassVar[str] = "starflower"
    allied_effect: ClassVar[bool] = True
    DESC: ClassVar[str] = "These darts are tipped with a starflower-based compound which infuses holy energy into their target. Allies and regular enemies will become blessed, but undead or demonic enemies will take heavy damage. The dart itself is still harmful to enemies, but will not harm allies."


class DisplacingDart(TippedDart):
    kind: Literal["displacing_dart"] = "displacing_dart"
    name: str = "Displacing Dart"
    seed: ClassVar[str] = "fadeleaf"
    DESC: ClassVar[str] = "These darts are tipped with a fadeleaf-based compound which will teleport their target a short distance away."


class BlindingDart(TippedDart):
    kind: Literal["blinding_dart"] = "blinding_dart"
    name: str = "Blinding Dart"
    seed: ClassVar[str] = "blindweed"
    DESC: ClassVar[str] = "These darts are tipped with a blindweed-based compound which will blind their target for a short time. They do not disorient however, so an enemy will still know where they last saw you."


TIPPED_DARTS: Dict[str, Type[TippedDart]] = {cls.seed: cls for cls in TippedDart.__subclasses__()}


def tipped_dart_for(plant_type: str, quantity: int = 1) -> TippedDart:
    """`TippedDart.getTipped`: the tipped dart a seed makes."""
    return TIPPED_DARTS[plant_type](quantity=quantity)
