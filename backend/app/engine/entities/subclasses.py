from typing import Any, Dict, Optional, Set

from pydantic import BaseModel, Field

from app.engine.entities.talent_enum import Subclass, ArmorAbilityType, Talent
from app.engine.entities.talent_data.tree import (  # noqa: F401
    CLASS_ABILITIES,
    CLASS_SUBCLASSES,
    CLASS_TALENT_BASE,
    TIER_MAX_POINTS,
    max_points,
)
from app.engine.entities.talent_list import ReplacementMap, TalentPoints

# Per-class talent data lives in talent_data/ (one module per hero class).
# The TALENT_* tables below merge them so external consumers keep importing
# everything from this module.
from app.engine.entities.talent_data.common import (  # noqa: E402
    COMMON_TALENT_DEFS,
    COMMON_TALENT_CLASS_REQ,
    COMMON_TALENT_TITLES,
    COMMON_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.warrior import (  # noqa: E402
    WARRIOR_TALENT_DEFS,
    WARRIOR_TALENT_CLASS_REQ,
    WARRIOR_TALENT_TITLES,
    WARRIOR_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.rogue import (  # noqa: E402
    ROGUE_TALENT_DEFS,
    ROGUE_TALENT_CLASS_REQ,
    ROGUE_TALENT_TITLES,
    ROGUE_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.mage import (  # noqa: E402
    MAGE_TALENT_DEFS,
    MAGE_TALENT_CLASS_REQ,
    MAGE_TALENT_TITLES,
    MAGE_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.huntress import (  # noqa: E402
    HUNTRESS_TALENT_DEFS,
    HUNTRESS_TALENT_CLASS_REQ,
    HUNTRESS_TALENT_TITLES,
    HUNTRESS_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.duelist import (  # noqa: E402
    DUELIST_TALENT_DEFS,
    DUELIST_TALENT_CLASS_REQ,
    DUELIST_TALENT_TITLES,
    DUELIST_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.cleric import (  # noqa: E402
    CLERIC_TALENT_DEFS,
    CLERIC_TALENT_CLASS_REQ,
    CLERIC_TALENT_TITLES,
    CLERIC_TALENT_DESCRIPTIONS,
)


# Maps talent name → (max_points, tier, subclass_required_or_None)
TALENT_DEFS: Dict[str, tuple[int, int, Optional[str]]] = {
    **COMMON_TALENT_DEFS,
    **WARRIOR_TALENT_DEFS,
    **ROGUE_TALENT_DEFS,
    **MAGE_TALENT_DEFS,
    **HUNTRESS_TALENT_DEFS,
    **DUELIST_TALENT_DEFS,
    **CLERIC_TALENT_DEFS,
}

# Talents restricted to a hero class (the engine otherwise gates only by
# subclass). Talents absent from this map are available to any class.
TALENT_CLASS_REQ: Dict[str, str] = {
    **COMMON_TALENT_CLASS_REQ,
    **WARRIOR_TALENT_CLASS_REQ,
    **ROGUE_TALENT_CLASS_REQ,
    **MAGE_TALENT_CLASS_REQ,
    **HUNTRESS_TALENT_CLASS_REQ,
    **DUELIST_TALENT_CLASS_REQ,
    **CLERIC_TALENT_CLASS_REQ,
}

# Every talent member must carry a definition (guards against an enum member
# added without a matching TALENT_DEFS entry).
_undefined = {m for m in Talent} - set(TALENT_DEFS)
assert not _undefined, f"talents missing TALENT_DEFS entries: {sorted(_undefined)}"


# Level thresholds where talent tiers unlock
TIER_UNLOCK_LEVELS: Dict[int, int] = {
    1: 2,
    2: 7,
    3: 13,
    4: 21,
}

# Combo moves (Gladiator) unlocked by combo count threshold, with UI tint.
COMBO_MOVES: Dict[str, dict] = {
    "clobber": {"count": 2, "tint": 0x00FF00},
    "slam": {"count": 4, "tint": 0xCCFF00},
    "parry": {"count": 6, "tint": 0xFFFF00},
    "crush": {"count": 8, "tint": 0xFFCC00},
    "fury": {"count": 10, "tint": 0xFF0000},
}

COST_ARMOR_ABILITY = 35  # Leap/Shockwave charge cost
COST_ENDURE = 50  # Endure charge cost (slightly higher)

# Heroic Energy (universal T4): reduces any armor ability's charge cost.
# [0,1,2,3,4] points -> multiplier.
HEROIC_ENERGY_MULT = (1.0, 0.88, 0.77, 0.68, 0.60)


def heroic_energy_mult(player: Any) -> float:
    """Universal armor-ability charge discount from the Heroic Energy talent."""
    pts = player.talent_info.level(Talent.HEROIC_ENERGY)
    return HEROIC_ENERGY_MULT[min(pts, 4)]

# Human-readable titles and descriptions served via /api/talents/{class}
TALENT_TITLES: Dict[str, str] = {
    **COMMON_TALENT_TITLES,
    **WARRIOR_TALENT_TITLES,
    **ROGUE_TALENT_TITLES,
    **MAGE_TALENT_TITLES,
    **HUNTRESS_TALENT_TITLES,
    **DUELIST_TALENT_TITLES,
    **CLERIC_TALENT_TITLES,
}

TALENT_DESCRIPTIONS: Dict[str, str] = {
    **COMMON_TALENT_DESCRIPTIONS,
    **WARRIOR_TALENT_DESCRIPTIONS,
    **ROGUE_TALENT_DESCRIPTIONS,
    **MAGE_TALENT_DESCRIPTIONS,
    **HUNTRESS_TALENT_DESCRIPTIONS,
    **DUELIST_TALENT_DESCRIPTIONS,
    **CLERIC_TALENT_DESCRIPTIONS,
}


class TalentInfo(BaseModel):
    talents: TalentPoints = Field(default_factory=TalentPoints)

    def get(self, name: str) -> int:
        return self.talents.get(name, 0)

    def has(self, name: str) -> bool:
        return self.talents.get(name, 0) > 0

    def level(self, name: str) -> int:
        return self.talents.get(name, 0)

    def max_level(self, name: str) -> int:
        return max_points(name)


class SubclassInfo(BaseModel):
    subclass: Optional[str] = None
    talent_info: TalentInfo = Field(default_factory=TalentInfo)
    # Available talent points per tier (tier → count). Player earns these when a
    # new tier unlocks (level 2, 7, 13, 21) and consumes them on upgrade_talent().
    talent_points: Dict[int, int] = Field(default_factory=dict)
    # Bonus talent points per tier, granted by Potion of Divine Inspiration.
    bonus_talent_points: Dict[int, int] = Field(default_factory=dict)
    # Tracks which milestone levels (2, 6, 13) have had their events emitted.
    # Prevents re-emission on subsequent level-ups and ensures events fire even
    # when a multi-level jump skips the exact milestone level.
    emitted_milestones: Set[int] = Field(default_factory=set, exclude=True)
    # Talents replaced via Scroll of Metamorphosis: {original_talent: replacement_talent}
    metamorphed_talents: ReplacementMap = Field(default_factory=ReplacementMap)
