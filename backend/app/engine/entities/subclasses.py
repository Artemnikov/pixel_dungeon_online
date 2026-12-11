from typing import Any, Dict, Optional, Set

from pydantic import BaseModel, Field

from app.engine.entities.talent_enum import Subclass, ArmorAbilityType, Talent  # noqa: F401
from app.engine.entities.talent_data.metamorphosis import record_replacement
from app.engine.entities.talent_list import ReplacementMap, TalentPoints
from app.engine.entities.talent_data.common import (
    COMMON_TALENT_TITLES,
    COMMON_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.warrior import (
    WARRIOR_TALENT_TITLES,
    WARRIOR_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.rogue import (
    ROGUE_TALENT_TITLES,
    ROGUE_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.mage import (
    MAGE_TALENT_TITLES,
    MAGE_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.huntress import (
    HUNTRESS_TALENT_TITLES,
    HUNTRESS_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.duelist import (
    DUELIST_TALENT_TITLES,
    DUELIST_TALENT_DESCRIPTIONS,
)
from app.engine.entities.talent_data.cleric import (
    CLERIC_TALENT_TITLES,
    CLERIC_TALENT_DESCRIPTIONS,
)

COST_ARMOR_ABILITY = 35  # Leap/Shockwave charge cost
COST_ENDURE = 50  # Endure charge cost (slightly higher)


def heroic_energy_mult(player: Any) -> float:
    """Universal armor-ability charge discount from the Heroic Energy talent."""
    return player.talents.fold("charge_use", 1.0)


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

    def metamorphose(self, replacing: str, talent: str) -> int:
        """`TalentButton` METAMORPH_REPLACE: `talent` takes `replacing`'s slot and
        points; returns the points carried over."""
        points = self.talent_info.talents.pop(replacing, 0)
        record_replacement(self.metamorphed_talents, replacing, talent)
        if points:
            self.talent_info.talents[talent] = points
        return points
